"""Read one draft subject or a JSON array of drafts with --batch."""
import json
import sys


def failure(text):
    lines = text.splitlines()
    if len(lines) != 1:
        return 'not_one_line'
    subject = lines[0].strip()
    if not subject:
        return 'empty'
    reasons = []
    if len(subject) > 72:
        reasons.append('over_72')
    if subject.endswith('.'):
        reasons.append('final_period')
    return ', '.join(reasons)


def reject(code):
    print(json.dumps({'error': code}))
    sys.exit(2)


def invalid_constant(value):
    raise ValueError


def limit_nesting(text):
    # Decoder recursion limits vary across Python versions. Bound containers
    # outside strings first and leave all syntax validation to json.loads.
    depth = 0
    quoted = escaped = False
    for char in text:
        if escaped:
            escaped = False
        elif quoted and char == '\\':
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted and char in '[{':
            depth += 1
            if depth > 16:
                reject('invalid_json')
        elif not quoted and char in ']}':
            depth -= 1


def batch():
    data = sys.stdin.buffer.read(65537)
    if len(data) > 65536:
        reject('too_large')
    try:
        text = data.decode('utf-8')
        limit_nesting(text)
        # Numbers cannot be subjects. Avoid Python's version-dependent integer
        # digit limit so a large valid number is still a type error.
        drafts = json.loads(text, parse_int=lambda _: None, parse_constant=invalid_constant)
    except UnicodeDecodeError:
        reject('invalid_utf8')
    except (ValueError, RecursionError):
        reject('invalid_json')
    if not isinstance(drafts, list):
        reject('not_array')
    if not drafts:
        reject('empty_array')
    if len(drafts) > 1024:
        reject('too_many')
    if not all(isinstance(text, str) for text in drafts):
        reject('non_string')
    try:
        for text in drafts:
            text.encode('utf-8')  # Reject lone surrogates from JSON escapes.
    except UnicodeEncodeError:
        reject('invalid_unicode')

    failures = {}
    verdict = []
    for index, text in enumerate(drafts, 1):
        reason = failure(text)
        verdict.append(not reason)
        if reason:
            failures[str(index)] = reason
    print(json.dumps({'VERDICT': verdict, 'failures': failures}))
    return int(bool(failures))


def main():
    if sys.argv[1:] == ['--batch']:
        return batch()
    if sys.argv[1:]:
        reject('usage')
    valid = not failure(sys.stdin.read())
    print(json.dumps({'valid': valid}))
    return 0 if valid else 1


if __name__ == '__main__':
    sys.exit(main())
