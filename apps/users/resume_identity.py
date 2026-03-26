import re

NAME_PREFIX_PATTERN = re.compile(r"^\s*name\s*[:\-]\s*([A-Za-z][A-Za-z .'-]{1,80})\s*$", re.IGNORECASE)

NON_NAME_KEYWORDS = {
    'resume',
    'curriculum',
    'vitae',
    'objective',
    'summary',
    'experience',
    'education',
    'skills',
    'projects',
    'profile',
    'contact',
    'phone',
    'email',
    'address',
    'linkedin',
    'github',
}

SKILL_HINT_WORDS = {
    'python',
    'django',
    'java',
    'javascript',
    'react',
    'angular',
    'sql',
    'tensorflow',
    'pytorch',
    'aws',
    'docker',
    'kubernetes',
}


def tokenize_person_name(value):
    if not value:
        return []
    tokens = re.findall(r"[A-Za-z]+", value.lower())
    return [token for token in tokens if len(token) > 1 and token not in NON_NAME_KEYWORDS]


def _is_plausible_name_line(line):
    if not line or any(char.isdigit() for char in line):
        return False

    words = re.findall(r"[A-Za-z]+", line)
    if not (2 <= len(words) <= 4):
        return False

    lowered = [word.lower() for word in words]
    if any(word in NON_NAME_KEYWORDS for word in lowered):
        return False
    if all(word in SKILL_HINT_WORDS for word in lowered):
        return False

    return True


def extract_name_from_resume(text):
    if not text:
        return None

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None

    for line in lines[:25]:
        match = NAME_PREFIX_PATTERN.match(line)
        if match:
            candidate_name = ' '.join(match.group(1).split())
            if 1 <= len(tokenize_person_name(candidate_name)) <= 4:
                return candidate_name

    first_line = lines[0]
    if _is_plausible_name_line(first_line):
        return ' '.join(word.title() for word in re.findall(r"[A-Za-z]+", first_line))

    return None


def get_registered_name(user):
    full_name = f"{(user.first_name or '').strip()} {(user.last_name or '').strip()}".strip()
    if full_name:
        return full_name, True
    return (user.username or '').strip(), False


def _normalize_registered_tokens(tokens, using_full_name):
    if using_full_name:
        return tokens

    filtered = [token for token in tokens if len(token) >= 3]
    if filtered:
        return filtered

    if tokens:
        return [tokens[0]]

    return []


def _looks_like_same_name_token(left, right):
    if len(left) < 3 or len(right) < 3:
        return False
    if left == right:
        return True
    return left.startswith(right) or right.startswith(left)


def validate_resume_owner(resume_text, user):
    registered_name, using_full_name = get_registered_name(user)
    registered_tokens = _normalize_registered_tokens(tokenize_person_name(registered_name), using_full_name)
    detected_name = extract_name_from_resume(resume_text)

    if not detected_name or not registered_tokens:
        return {
            'is_match': True,
            'detected_name': detected_name,
            'reason': '',
        }

    detected_tokens = set(tokenize_person_name(detected_name))
    overlap = set(registered_tokens).intersection(detected_tokens)

    if using_full_name and len(registered_tokens) >= 2:
        is_match = len(overlap) >= 2 or (len(overlap) == 1 and len(detected_tokens) == 1)
    else:
        is_match = len(overlap) >= 1
        if not is_match:
            is_match = any(
                _looks_like_same_name_token(reg_token, det_token)
                for reg_token in registered_tokens
                for det_token in detected_tokens
            )

    if is_match:
        return {
            'is_match': True,
            'detected_name': detected_name,
            'reason': '',
        }

    return {
        'is_match': False,
        'detected_name': detected_name,
        'reason': (
            f"Resume appears to belong to '{detected_name}', which does not match your registered name "
            f"'{registered_name}'."
        ),
    }
