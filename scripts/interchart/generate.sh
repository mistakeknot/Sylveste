#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INTERCHART_DIR="$SCRIPT_DIR"
TEMPLATES_DIR="$INTERCHART_DIR/templates"
DEFAULT_ROOT="$(git -C "$INTERCHART_DIR" rev-parse --show-toplevel 2>/dev/null || (cd "$INTERCHART_DIR/../.." && pwd))"
SYLVESTE_ROOT="${1:-$DEFAULT_ROOT}"
OUTPUT="${2:-$SYLVESTE_ROOT/docs/diagrams/ecosystem.html}"

refuse() {
  echo "interchart: REFUSING TO WRITE — $1" >&2
  echo "  output left untouched: $OUTPUT" >&2
  if [ -n "${BASELINE_HTML:-}" ] && [ "$BASELINE_HTML" != "$OUTPUT" ]; then
    echo "  baseline left untouched: $BASELINE_HTML" >&2
  fi
  exit 3
}

# --- Guard 1: the root must actually be the monorepo -------------------------
# A wrong SYLVESTE_ROOT is the failure that has hit this generator three times:
# fixed at the artefact level in d9e56df (2026-07-23), recurred in bb3725e
# (2026-07-24), and reproduced again on 2026-07-27.
#
# Passing a subdirectory as the root produces two symptoms from one wrong
# argument: the scan sees almost nothing (6 nodes / 4 edges instead of
# ~244-249 / ~320-325), and because OUTPUT defaults to
# "$SYLVESTE_ROOT/docs/diagrams/ecosystem.html" the write is redirected into
# the wrong directory. The result is internally consistent and looks like an
# ordinary regeneration, which is why it kept surviving review.
#
# This check makes a wrong answer loud instead of plausible.
if [ ! -d "$SYLVESTE_ROOT/interverse" ] || [ ! -d "$SYLVESTE_ROOT/os" ]; then
  echo "interchart: '$SYLVESTE_ROOT' is not the Sylveste monorepo root" >&2
  echo "  expected both interverse/ and os/ directly beneath it" >&2
  echo "  pass it explicitly, e.g. bash scripts/interchart/generate.sh \"\$(git rev-parse --show-toplevel)\"" >&2
  exit 2
fi

# Run scanner, capturing warnings separately so a missing input is a fact we can
# act on rather than a line that scrolls past.
SCAN_WARN="$(mktemp)"
TMP_OUT=""
TMP_CACHE=""
TMP_DST=""
trap 'rm -f "${SCAN_WARN:-}" "${TMP_OUT:-}" "${TMP_CACHE:-}" "${TMP_DST:-}"' EXIT
DATA=$(node "$SCRIPT_DIR/scan.js" "$SYLVESTE_ROOT" 2>"$SCAN_WARN")

# --- Guard 0: refuse a scan whose inputs were missing ------------------------
#
# The ratio guard below catches catastrophe, not shortfall. When scan.js looked
# for os/clavain (lowercase) it found nothing on Linux, silently dropped the hub
# and everything it contributes, and produced 219 nodes where the Mac produced
# 244. 219/244 is 0.90 — no ratio threshold you would actually set catches that,
# because you cannot distinguish "a smaller estate" from "a broken scanner" by
# counting the output.
#
# You can distinguish them by looking at the INPUTS. A missing directory is not
# a smaller estate; it is a question the scanner could not answer. So: any
# absence the scanner marks 'missing-input:' is fatal, and nothing is written.
# Absences with a documented fallback (Interforge -> external ref) stay warnings.
#
# Escape hatch for a genuinely smaller checkout (a cloud runner, a partial
# clone): INTERCHART_ALLOW_MISSING=1. It is deliberately not the default —
# silently tolerating absent inputs is the whole defect.
MISSING="$(grep -E '^missing-input:' "$SCAN_WARN" || true)"
if [ -n "$MISSING" ] && [ "${INTERCHART_ALLOW_MISSING:-0}" != "1" ]; then
  echo "interchart: REFUSING TO WRITE — the scan could not see all its inputs" >&2
  printf '%s\n' "$MISSING" | sed 's/^/  /' >&2
  echo "  A missing input yields a quietly smaller diagram, which no node-count" >&2
  echo "  threshold can distinguish from a genuinely smaller estate." >&2
  echo "  Fix the path, or set INTERCHART_ALLOW_MISSING=1 if this checkout is" >&2
  echo "  legitimately partial." >&2
  exit 4
fi
# Warnings that are not absences still belong on stderr.
[ -s "$SCAN_WARN" ] && cat "$SCAN_WARN" >&2

# Count nodes/edges
NODE_COUNT=$(echo "$DATA" | node -e "let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>console.log(JSON.parse(d).stats.nodes))")
EDGE_COUNT=$(echo "$DATA" | node -e "let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>console.log(JSON.parse(d).stats.edges))")

# --- Guard 2: refuse a collapsed scan ---------------------------------------
# Nothing in `git status` distinguishes a good regeneration from a failed one —
# both show as ' M'. The only signal available before the write is the scan's
# own scale against the artefact it is about to replace.
#
# THRESHOLD DERIVATION (re-derive before changing, do not tune by feel).
# Node counts for this artefact across its 12 commits, Feb–Jul 2026:
#   121, 121, 121, 121, 124, 188, 188, 188, 145, 244   (current scan: 249)
# The largest legitimate DECREASE in that series is 188 -> 145: -22.9%, on
# 2026-04-05, a real estate consolidation. The failure mode is 249 -> 6:
# -97.6%. A ratio of 0.5 sits ~2x above the worst real drop and ~2x below the
# observed failure, so it tolerates consolidation and still catches a collapse.
#
# Deliberately NOT tighter: 0.9 would have fired on the Apr 5 consolidation,
# and a guard that trips on legitimate change is one people learn to bypass.
# See docs/solutions/2026-07-25-unattended-work-needs-a-stopped-signal.md
# § "alarm thresholds have two failure modes".
COLLAPSE_RATIO="${INTERCHART_COLLAPSE_RATIO:-0.5}"

# Absolute floor, for when there is no prior artefact to compare against — or
# when the prior one is itself already poisoned. That is not hypothetical:
# data/scan.json carries 6 nodes in HEAD, so a cache-relative check would have
# compared 6 against 6 and passed. The smallest count ever recorded is 121 and
# the monorepo carries 60+ plugins, so anything under 20 has not found the
# estate at all.
MIN_NODES="${INTERCHART_MIN_NODES:-20}"

if [ "$NODE_COUNT" -lt "$MIN_NODES" ]; then
  refuse "scan found $NODE_COUNT nodes, below the absolute floor of $MIN_NODES.
  '$SYLVESTE_ROOT' does not look like a populated monorepo — a root-repo git
  worktree materialises almost none of the ~115 nested repos, which produces
  exactly this. See scripts/check-worktree-nested-repos.sh in the monorepo.
  Override with INTERCHART_MIN_NODES=<n> only if the shrink is real."
fi

BASELINE_HTML=""
REQUIRE_BASELINE=0
if [ -n "${INTERCHART_BASELINE_HTML:-}" ]; then
  BASELINE_HTML="$INTERCHART_BASELINE_HTML"
  REQUIRE_BASELINE=1
elif [ -e "$OUTPUT" ] || [ -L "$OUTPUT" ]; then
  BASELINE_HTML="$OUTPUT"
  REQUIRE_BASELINE=1
fi

extract_baseline_node_count() {
  node - "$1" <<'NODE'
'use strict';

const fs = require('fs');

function fail(msg) {
  process.stderr.write(msg + '\n');
  process.exit(1);
}

let html;
try {
  html = fs.readFileSync(process.argv[2], 'utf8');
} catch (err) {
  fail(`cannot read baseline HTML: ${err.message}`);
}

function findTagEnd(src, startIdx) {
  let j = startIdx;
  let quote = null;
  while (j < src.length) {
    const ch = src[j];
    if (quote) {
      if (ch === quote) quote = null;
    } else if (ch === '"' || ch === "'") {
      quote = ch;
    } else if (ch === '>') {
      return j;
    }
    j++;
  }
  return -1;
}

function skipRawElement(src, startIdx, tagName) {
  const closeRe = new RegExp(`</${tagName}\\s*>`, 'ig');
  closeRe.lastIndex = startIdx;
  const m = closeRe.exec(src);
  if (!m) return -1;
  return m.index + m[0].length;
}

function extractInlineScripts(src) {
  const scripts = [];
  let i = 0;
  const len = src.length;
  while (i < len) {
    if (src.startsWith('<!--', i)) {
      const end = src.indexOf('-->', i + 4);
      if (end === -1) break;
      i = end + 3;
      continue;
    }
    if (src[i] === '<') {
      const rawMatch = /^<(style|textarea|title)(?=[\s/>])/i.exec(src.slice(i, i + 12));
      if (rawMatch) {
        const tagEnd = findTagEnd(src, i + rawMatch[0].length);
        if (tagEnd === -1) return { ok: false, error: `malformed HTML: unclosed <${rawMatch[1]}> start tag` };
        const nextIdx = skipRawElement(src, tagEnd + 1, rawMatch[1]);
        if (nextIdx === -1) return { ok: false, error: `malformed HTML: unclosed <${rawMatch[1]}> element` };
        i = nextIdx;
        continue;
      }
      if (/^<script(?=[\s/>])/i.test(src.slice(i, i + 9))) {
        const j = findTagEnd(src, i + 7);
        if (j === -1) {
          return { ok: false, error: 'malformed HTML: unclosed <script> start tag' };
        }
        const attrs = src.slice(i + 7, j);
        const bodyStart = j + 1;
        const rest = src.slice(bodyStart);
        const closeMatch = /<\/script\s*>/i.exec(rest);
        if (!closeMatch) {
          return { ok: false, error: 'malformed HTML: unclosed <script> element' };
        }
        const body = rest.slice(0, closeMatch.index);
        const hasSrc = /(?:^|\s)src(?:\s*=|\s|$)/i.test(attrs);
        const typeMatch = attrs.match(/(?:^|\s)type\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/i);
        const scriptType = typeMatch ? (typeMatch[1] || typeMatch[2] || typeMatch[3] || '').trim().toLowerCase() : '';
        const isJsType = !scriptType || [
          'text/javascript',
          'application/javascript',
          'text/ecmascript',
          'application/ecmascript',
          'module'
        ].includes(scriptType);
        if (!hasSrc && isJsType) {
          scripts.push(body);
        }
        i = bodyStart + closeMatch.index + closeMatch[0].length;
        continue;
      }
    }
    i++;
  }
  return { ok: true, scripts };
}

const REGEX_PREV_KEYWORDS = new Set([
  'return', 'case', 'throw', 'typeof', 'void', 'delete',
  'in', 'instanceof', 'of', 'new', 'else', 'do', 'yield', 'await'
]);

const REGEX_PREV_PUNCT = new Set([
  '', '(', '[', '{', ',', ';', ':', '!', '?', '=', '&', '|', '^', '~', '+', '-', '*', '%', '<', '>'
]);

function extractJsonObjectSpan(src, startIdx) {
  if (src[startIdx] !== '{') return null;
  let i = startIdx;
  let depth = 0;
  let inString = false;
  while (i < src.length) {
    const ch = src[i];
    if (inString) {
      if (ch === '\\') {
        i += 2;
        continue;
      }
      if (ch === '"') inString = false;
      i++;
      continue;
    }
    if (ch === '"') {
      inString = true;
      i++;
      continue;
    }
    if (ch === '{') {
      depth++;
    } else if (ch === '}') {
      depth--;
      if (depth === 0) {
        return { raw: src.slice(startIdx, i + 1), endIdx: i + 1 };
      }
    }
    i++;
  }
  return null;
}

function isJsLineTerminator(ch) {
  return ch === '\n' || ch === '\r' || ch === '\u2028' || ch === '\u2029';
}

function skipWsAndComments(src, idx) {
  let i = idx;
  while (i < src.length) {
    if (/\s/.test(src[i])) {
      i++;
    } else if (src[i] === '/' && src[i + 1] === '/') {
      i += 2;
      while (i < src.length && !isJsLineTerminator(src[i])) i++;
    } else if (src[i] === '/' && src[i + 1] === '*') {
      const end = src.indexOf('*/', i + 2);
      if (end === -1) return -1;
      i = end + 2;
    } else {
      break;
    }
  }
  return i;
}

function parseStrictJson(text) {
  let pos = 0;
  const len = text.length;
  const MAX_DEPTH = 512;

  function syntaxErr(msg) {
    return new SyntaxError(`${msg} at position ${pos}`);
  }

  function skipWs() {
    while (pos < len) {
      const c = text.charCodeAt(pos);
      if (c === 0x20 || c === 0x09 || c === 0x0a || c === 0x0d) pos++;
      else break;
    }
  }

  function parseString() {
    if (text[pos] !== '"') throw syntaxErr('expected string');
    pos++;
    let out = '';
    let chunkStart = pos;
    while (pos < len) {
      const code = text.charCodeAt(pos);
      if (code === 0x22) {
        out += text.slice(chunkStart, pos);
        pos++;
        return out;
      }
      if (code < 0x20) throw syntaxErr('unescaped control character in string');
      if (code === 0x5c) {
        out += text.slice(chunkStart, pos);
        pos++;
        if (pos >= len) throw syntaxErr('unterminated escape in string');
        const esc = text[pos++];
        if (esc === '"') out += '"';
        else if (esc === '\\') out += '\\';
        else if (esc === '/') out += '/';
        else if (esc === 'b') out += '\b';
        else if (esc === 'f') out += '\f';
        else if (esc === 'n') out += '\n';
        else if (esc === 'r') out += '\r';
        else if (esc === 't') out += '\t';
        else if (esc === 'u') {
          if (pos + 4 > len) throw syntaxErr('incomplete unicode escape');
          const hex = text.slice(pos, pos + 4);
          if (!/^[0-9a-fA-F]{4}$/.test(hex)) throw syntaxErr('invalid unicode escape');
          out += String.fromCharCode(parseInt(hex, 16));
          pos += 4;
        } else {
          throw syntaxErr(`invalid escape character "\\${esc}"`);
        }
        chunkStart = pos;
        continue;
      }
      pos++;
    }
    throw syntaxErr('unterminated string');
  }

  function parseNumber() {
    const start = pos;
    if (text[pos] === '-') pos++;
    if (pos >= len) throw syntaxErr('invalid number');
    if (text[pos] === '0') {
      pos++;
      if (pos < len && text[pos] >= '0' && text[pos] <= '9') {
        throw syntaxErr('leading zeros are not allowed in JSON numbers');
      }
    } else if (text[pos] >= '1' && text[pos] <= '9') {
      while (pos < len && text[pos] >= '0' && text[pos] <= '9') pos++;
    } else {
      throw syntaxErr('invalid number');
    }
    if (pos < len && text[pos] === '.') {
      pos++;
      if (pos >= len || text[pos] < '0' || text[pos] > '9') {
        throw syntaxErr('invalid fractional number');
      }
      while (pos < len && text[pos] >= '0' && text[pos] <= '9') pos++;
    }
    if (pos < len && (text[pos] === 'e' || text[pos] === 'E')) {
      pos++;
      if (pos < len && (text[pos] === '+' || text[pos] === '-')) pos++;
      if (pos >= len || text[pos] < '0' || text[pos] > '9') {
        throw syntaxErr('invalid exponent in number');
      }
      while (pos < len && text[pos] >= '0' && text[pos] <= '9') pos++;
    }
    return Number(text.slice(start, pos));
  }

  function parseArray(depth) {
    if (depth > MAX_DEPTH) throw syntaxErr('maximum JSON nesting depth exceeded');
    pos++;
    const arr = [];
    skipWs();
    if (pos < len && text[pos] === ']') {
      pos++;
      return arr;
    }
    while (true) {
      skipWs();
      arr.push(parseValue(depth + 1));
      skipWs();
      if (pos >= len) throw syntaxErr('unterminated array');
      if (text[pos] === ']') {
        pos++;
        return arr;
      }
      if (text[pos] !== ',') throw syntaxErr('expected "," or "]" in array');
      pos++;
    }
  }

  function parseObject(depth) {
    if (depth > MAX_DEPTH) throw syntaxErr('maximum JSON nesting depth exceeded');
    pos++;
    const obj = Object.create(null);
    const seen = new Set();
    skipWs();
    if (pos < len && text[pos] === '}') {
      pos++;
      return obj;
    }
    while (true) {
      skipWs();
      if (pos >= len || text[pos] !== '"') throw syntaxErr('expected string key in object');
      const key = parseString();
      if (seen.has(key)) throw syntaxErr(`duplicate JSON key ${JSON.stringify(key)}`);
      seen.add(key);
      skipWs();
      if (pos >= len || text[pos] !== ':') throw syntaxErr('expected ":" after object key');
      pos++;
      skipWs();
      obj[key] = parseValue(depth + 1);
      skipWs();
      if (pos >= len) throw syntaxErr('unterminated object');
      if (text[pos] === '}') {
        pos++;
        return obj;
      }
      if (text[pos] !== ',') throw syntaxErr('expected "," or "}" in object');
      pos++;
    }
  }

  function parseValue(depth) {
    skipWs();
    if (pos >= len) throw syntaxErr('unexpected end of JSON');
    const ch = text[pos];
    if (ch === '{') return parseObject(depth);
    if (ch === '[') return parseArray(depth);
    if (ch === '"') return parseString();
    if (ch === '-' || (ch >= '0' && ch <= '9')) return parseNumber();
    if (text.startsWith('true', pos)) { pos += 4; return true; }
    if (text.startsWith('false', pos)) { pos += 5; return false; }
    if (text.startsWith('null', pos)) { pos += 4; return null; }
    throw syntaxErr(`unexpected token ${JSON.stringify(ch)}`);
  }

  const value = parseValue(0);
  skipWs();
  if (pos !== len) throw syntaxErr(`unexpected trailing token ${JSON.stringify(text[pos])}`);
  return value;
}

function scanScriptForDataAssignments(src) {
  const matches = [];
  let i = 0;
  const len = src.length;
  let braceDepth = 0;
  let parenDepth = 0;
  let bracketDepth = 0;
  const templateBraceDepths = [];
  let prevTokType = 'punct';
  let prevTokVal = '';
  let recentTopTokens = [];

  function pushTopToken(type, val) {
    if (braceDepth === 0 && parenDepth === 0 && bracketDepth === 0) {
      recentTopTokens.push({ type, val });
      if (recentTopTokens.length > 4) recentTopTokens.shift();
    } else {
      recentTopTokens = [];
    }
  }

  function scanTemplateContinuation() {
    while (i < len) {
      if (src[i] === '\\') {
        i += 2;
        continue;
      }
      if (src[i] === '`') {
        i++;
        prevTokType = 'literal';
        prevTokVal = '`';
        pushTopToken('literal', '`');
        return true;
      }
      if (src[i] === '$' && src[i + 1] === '{') {
        templateBraceDepths.push(braceDepth);
        braceDepth++;
        i += 2;
        prevTokType = 'punct';
        prevTokVal = '{';
        recentTopTokens = [];
        return true;
      }
      i++;
    }
    return false;
  }

  while (i < len) {
    const ch = src[i];
    if (/\s/.test(ch)) {
      i++;
      continue;
    }
    if (ch === '/' && src[i + 1] === '/') {
      i += 2;
      while (i < len && !isJsLineTerminator(src[i])) i++;
      continue;
    }
    if (ch === '/' && src[i + 1] === '*') {
      const end = src.indexOf('*/', i + 2);
      if (end === -1) return { ok: false, error: 'unclosed block comment in <script>' };
      i = end + 2;
      continue;
    }
    if (ch === '"' || ch === "'") {
      const quote = ch;
      i++;
      while (i < len && src[i] !== quote) {
        if (src[i] === '\\') i++;
        i++;
      }
      if (i >= len) return { ok: false, error: 'unclosed string literal in <script>' };
      i++;
      prevTokType = 'literal';
      prevTokVal = quote;
      pushTopToken('literal', quote);
      continue;
    }
    if (ch === '`') {
      i++;
      if (!scanTemplateContinuation()) {
        return { ok: false, error: 'unclosed template literal in <script>' };
      }
      continue;
    }
    if (ch === '/') {
      const canBeRegex =
        (prevTokType === 'punct' && REGEX_PREV_PUNCT.has(prevTokVal)) ||
        (prevTokType === 'ident' && REGEX_PREV_KEYWORDS.has(prevTokVal));
      if (canBeRegex) {
        i++;
        let inClass = false;
        let closed = false;
        while (i < len) {
          const rc = src[i];
          if (rc === '\\') {
            i += 2;
            continue;
          }
          if (rc === '[') inClass = true;
          else if (rc === ']') inClass = false;
          else if (rc === '/' && !inClass) {
            i++;
            while (i < len && /[a-z]/i.test(src[i])) i++;
            closed = true;
            break;
          } else if (isJsLineTerminator(rc)) {
            return { ok: false, error: 'unterminated regex literal in <script>' };
          }
          i++;
        }
        if (!closed) return { ok: false, error: 'unterminated regex literal in <script>' };
        prevTokType = 'literal';
        prevTokVal = '/';
        pushTopToken('literal', '/');
        continue;
      }
      if (src[i + 1] === '=') i += 2;
      else i++;
      prevTokType = 'punct';
      prevTokVal = '/';
      pushTopToken('punct', '/');
      continue;
    }
    if (/[A-Za-z_$]/.test(ch)) {
      let j = i + 1;
      while (j < len && /[A-Za-z0-9_$]/.test(src[j])) j++;
      const ident = src.slice(i, j);
      i = j;
      prevTokType = 'ident';
      prevTokVal = ident;
      pushTopToken('ident', ident);
      continue;
    }
    if (/[0-9]/.test(ch)) {
      let j = i + 1;
      while (j < len && /[0-9a-zA-Z_.]/.test(src[j])) j++;
      i = j;
      prevTokType = 'number';
      prevTokVal = '0';
      pushTopToken('number', '0');
      continue;
    }
    if (ch === '{') {
      braceDepth++;
      i++;
      prevTokType = 'punct';
      prevTokVal = '{';
      recentTopTokens = [];
      continue;
    }
    if (ch === '}') {
      braceDepth--;
      if (braceDepth < 0) return { ok: false, error: 'unbalanced braces in <script>' };
      i++;
      if (templateBraceDepths.length > 0 && braceDepth === templateBraceDepths[templateBraceDepths.length - 1]) {
        templateBraceDepths.pop();
        if (!scanTemplateContinuation()) {
          return { ok: false, error: 'unclosed template literal in <script>' };
        }
        continue;
      }
      prevTokType = 'punct';
      prevTokVal = '}';
      pushTopToken('punct', '}');
      continue;
    }
    if (ch === '(') { parenDepth++; i++; prevTokType = 'punct'; prevTokVal = '('; recentTopTokens = []; continue; }
    if (ch === ')') {
      parenDepth--;
      if (parenDepth < 0) return { ok: false, error: 'unbalanced parens in <script>' };
      i++;
      prevTokType = 'punct';
      prevTokVal = ')';
      pushTopToken('punct', ')');
      continue;
    }
    if (ch === '[') { bracketDepth++; i++; prevTokType = 'punct'; prevTokVal = '['; recentTopTokens = []; continue; }
    if (ch === ']') {
      bracketDepth--;
      if (bracketDepth < 0) return { ok: false, error: 'unbalanced brackets in <script>' };
      i++;
      prevTokType = 'punct';
      prevTokVal = ']';
      pushTopToken('punct', ']');
      continue;
    }
    if (ch === '=' && src[i + 1] !== '=' && src[i + 1] !== '>') {
      if (braceDepth === 0 && parenDepth === 0 && bracketDepth === 0 && recentTopTokens.length >= 1) {
        const tPrev = recentTopTokens[recentTopTokens.length - 1];
        const tDecl = recentTopTokens.length >= 2 ? recentTopTokens[recentTopTokens.length - 2] : null;
        const tBefore = recentTopTokens.length >= 3 ? recentTopTokens[recentTopTokens.length - 3] : null;
        if (tPrev.type === 'ident' && tPrev.val === 'data' && (!tDecl || tDecl.val !== '.')) {
          const validConstDecl =
            tDecl &&
            tDecl.type === 'ident' &&
            tDecl.val === 'const' &&
            (!tBefore || tBefore.val !== '.');
          if (!validConstDecl) {
            return { ok: false, error: 'non-canonical top-level assignment to "data" in <script>' };
          }
          const valStart = skipWsAndComments(src, i + 1);
          if (valStart === -1 || valStart >= len || src[valStart] !== '{') {
            return { ok: false, error: 'embedded data assignment is not a JSON object literal' };
          }
          const span = extractJsonObjectSpan(src, valStart);
          if (!span) {
            return { ok: false, error: 'unterminated JSON object in embedded data assignment' };
          }
          const afterIdx = skipWsAndComments(src, span.endIdx);
          if (afterIdx === -1) {
            return { ok: false, error: 'unclosed comment after embedded data payload' };
          }
          if (afterIdx >= len || src[afterIdx] !== ';') {
            return { ok: false, error: 'embedded data payload must be terminated by an explicit ";"' };
          }
          matches.push({ decl: 'const', raw: span.raw });
          i = afterIdx + 1;
          prevTokType = 'punct';
          prevTokVal = ';';
          recentTopTokens = [{ type: 'punct', val: ';' }];
          continue;
        }
      }
      i++;
      prevTokType = 'punct';
      prevTokVal = '=';
      pushTopToken('punct', '=');
      continue;
    }

    const two = src.slice(i, i + 2);
    if (two === '++' || two === '--') {
      i += 2;
      prevTokType = 'punct';
      prevTokVal = two;
      pushTopToken('punct', two);
      continue;
    }
    if (two === '==' || two === '!=' || two === '<=' || two === '>=' || two === '&&' || two === '||' || two === '=>') {
      i += 2;
      prevTokType = 'punct';
      prevTokVal = two[1];
      pushTopToken('punct', two);
      continue;
    }
    i++;
    prevTokType = 'punct';
    prevTokVal = ch;
    pushTopToken('punct', ch);
  }
  if (braceDepth !== 0 || parenDepth !== 0 || bracketDepth !== 0 || templateBraceDepths.length !== 0) {
    return { ok: false, error: 'unbalanced delimiters in <script>' };
  }
  return { ok: true, matches };
}

const scriptRes = extractInlineScripts(html);
if (!scriptRes.ok) fail(scriptRes.error);

const allMatches = [];
for (const scriptBody of scriptRes.scripts) {
  const scanRes = scanScriptForDataAssignments(scriptBody);
  if (!scanRes.ok) fail(scanRes.error);
  allMatches.push(...scanRes.matches);
}

if (allMatches.length === 0) {
  fail('no embedded interchart "const data = { ... }" payload found');
}
if (allMatches.length > 1) {
  fail(`ambiguous baseline: found ${allMatches.length} embedded "data" payload assignments`);
}
if (allMatches[0].decl !== 'const') {
  fail(`embedded payload must use "const data = { ... }", found "${allMatches[0].decl} data"`);
}

let payload;
try {
  payload = parseStrictJson(allMatches[0].raw);
} catch (err) {
  fail(`embedded data payload is not valid JSON: ${err.message}`);
}

if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
  fail('embedded data payload must be a JSON object');
}
if (!payload.stats || typeof payload.stats !== 'object' || Array.isArray(payload.stats)) {
  fail('embedded data payload missing stats object');
}

const statsNodes = payload.stats.nodes;
if (typeof statsNodes !== 'number' || !Number.isSafeInteger(statsNodes) || statsNodes <= 0) {
  fail(`embedded data payload has invalid non-positive stats.nodes (${JSON.stringify(statsNodes)})`);
}

if (!Array.isArray(payload.nodes)) {
  fail('embedded data payload missing required nodes array');
}
if (payload.nodes.length !== statsNodes) {
  fail(`embedded data payload stats.nodes (${statsNodes}) does not match nodes.length (${payload.nodes.length})`);
}
for (let k = 0; k < payload.nodes.length; k++) {
  const entry = payload.nodes[k];
  if (!entry || typeof entry !== 'object' || Array.isArray(entry)) {
    fail(`embedded data payload nodes[${k}] must be a JSON object`);
  }
}

process.stdout.write(String(statsNodes));
NODE
}

OLD_NODES=""
if [ "$REQUIRE_BASELINE" -eq 1 ]; then
  if [ ! -f "$BASELINE_HTML" ] || [ ! -r "$BASELINE_HTML" ]; then
    refuse "baseline '$BASELINE_HTML' is missing or unreadable (refusing to skip Guard 2)."
  fi
  if ! OLD_NODES="$(extract_baseline_node_count "$BASELINE_HTML" 2>&1)"; then
    refuse "unusable baseline '$BASELINE_HTML': $OLD_NODES"
  fi
  if ! [[ "$OLD_NODES" =~ ^[1-9][0-9]*$ ]]; then
    refuse "unusable baseline '$BASELINE_HTML': invalid parsed node count '$OLD_NODES'"
  fi

  set +e
  node -e "const n=Number(process.argv[1]), o=Number(process.argv[2]), r=Number(process.argv[3]); if (!Number.isFinite(n) || !Number.isFinite(o) || !Number.isFinite(r) || r < 0) process.exit(2); process.exit(n < o * r ? 10 : 0);" "$NODE_COUNT" "$OLD_NODES" "$COLLAPSE_RATIO"
  collapse_rc=$?
  set -e
  if [ "$collapse_rc" -eq 10 ]; then
    pct=$(node -e "console.log((100*(1-Number(process.argv[1])/Number(process.argv[2]))).toFixed(1))" "$NODE_COUNT" "$OLD_NODES")
    refuse "scan collapsed: $OLD_NODES nodes -> $NODE_COUNT (-${pct}%), past the
  ${COLLAPSE_RATIO} floor. The existing artefact is intact and was NOT replaced.
  If this shrink is real, re-run with INTERCHART_COLLAPSE_RATIO=0 to accept it."
  elif [ "$collapse_rc" -ne 0 ]; then
    refuse "invalid INTERCHART_COLLAPSE_RATIO='$COLLAPSE_RATIO' (expected a non-negative number)"
  fi
fi

apply_dest_mode() {
  local src="$1"
  local dest="$2"
  if [ -e "$dest" ]; then
    if ! chmod --reference="$dest" "$src" 2>/dev/null; then
      node -e "const fs=require('fs'); fs.chmodSync(process.argv[1], fs.statSync(process.argv[2]).mode & 0o7777);" "$src" "$dest"
    fi
  else
    local mask mode
    mask="$(umask)"
    mode="$(printf '%04o' $(( 8#0644 & ~8#${mask} )))"
    chmod "$mode" "$src"
  fi
}

# Render template into a staging file first so that cache and output writes only
# happen after all guards AND template substitution have succeeded.
TMP_OUT=$(mktemp)

node -e "
  const fs = require('fs');
  let data = '';
  process.stdin.on('data', c => data += c);
  process.stdin.on('end', () => {
    const tmpl = fs.readFileSync(process.argv[1], 'utf8');
    if (!tmpl.includes('/*DATA_PLACEHOLDER*/')) {
      process.stderr.write('interchart: template missing /*DATA_PLACEHOLDER*/\n');
      process.exit(1);
    }
    const out = tmpl.replace('/*DATA_PLACEHOLDER*/', data.trim());
    fs.writeFileSync(process.argv[2], out);
  });
" "$TEMPLATES_DIR/ecosystem.html" "$TMP_OUT" <<< "$DATA"

# Refresh the checked-in scan cache atomically only after all guards and render
# pass, ignoring timestamp-only churn so ad-hoc runs do not dirty the repo.
SCAN_CACHE="${INTERCHART_SCAN_CACHE:-$INTERCHART_DIR/data/scan.json}"
if [ "${INTERCHART_SKIP_CACHE:-0}" != "1" ]; then
  mkdir -p "$(dirname "$SCAN_CACHE")"
  NEW_CANONICAL=$(printf '%s\n' "$DATA" | node -e "let d='';process.stdin.on('data',c=>d+=c);process.stdin.on('end',()=>{const j=JSON.parse(d); j.generated='__CANONICALIZED__'; process.stdout.write(JSON.stringify(j));})")
  OLD_CANONICAL=""
  if [ -f "$SCAN_CACHE" ]; then
    OLD_CANONICAL=$(node -e "const fs=require('fs'); try { const j=JSON.parse(fs.readFileSync(process.argv[1], 'utf8')); j.generated='__CANONICALIZED__'; process.stdout.write(JSON.stringify(j)); } catch {}" "$SCAN_CACHE")
  fi
  if [ "$NEW_CANONICAL" != "$OLD_CANONICAL" ]; then
    TMP_CACHE="$(mktemp "$(dirname "$SCAN_CACHE")/.scan.json.XXXXXX")"
    printf '%s\n' "$DATA" > "$TMP_CACHE"
    apply_dest_mode "$TMP_CACHE" "$SCAN_CACHE"
    mv -f "$TMP_CACHE" "$SCAN_CACHE"
    TMP_CACHE=""
  fi
fi

# Write HTML output only when its canonicalised content actually differs.
# Previously this was an unconditional write with a fresh "generated"
# timestamp, so *every* run dirtied the repo even when nothing had changed —
# the same churn the scan cache above was already guarded against. The guard
# existed for the cache and not for the artefact anyone looks at.
mkdir -p "$(dirname "$OUTPUT")"

canonical_hash() {
  node -e "const fs=require('fs'),crypto=require('crypto');let t=fs.readFileSync(process.argv[1],'utf8');t=t.replace(/(\"generated\"\s*:\s*\")[^\"]+(\")/, '\$1__CANONICALIZED__\$2');process.stdout.write(crypto.createHash('sha256').update(t).digest('hex'));" "$1"
}

if [ -f "$OUTPUT" ] && [ "$(canonical_hash "$OUTPUT")" = "$(canonical_hash "$TMP_OUT")" ]; then
  echo "Unchanged: $OUTPUT ($NODE_COUNT nodes, $EDGE_COUNT edges)"
  exit 0
fi

TMP_DST="$(mktemp "$(dirname "$OUTPUT")/.ecosystem.html.XXXXXX")"
cp -f "$TMP_OUT" "$TMP_DST"
apply_dest_mode "$TMP_DST" "$OUTPUT"
mv -f "$TMP_DST" "$OUTPUT"
TMP_DST=""
echo "Generated: $OUTPUT ($NODE_COUNT nodes, $EDGE_COUNT edges)"
