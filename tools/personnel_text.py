import re
import unicodedata

_BENGALI = re.compile(r'[\u0980-\u09ff]+')
_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
_VOWELS = dict(zip('অআইঈউঊঋএঐওঔ', ('o', 'a', 'i', 'i', 'u', 'u', 'ri', 'e', 'oi', 'o', 'ou')))
_SIGNS = dict(zip('ািীুূৃেৈোৌ', ('a', 'i', 'i', 'u', 'u', 'ri', 'e', 'oi', 'o', 'ou')))
_CONSONANTS = dict(
    zip(
        'কখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহড়ঢ়য়ৎ',
        (
            'k',
            'kh',
            'g',
            'gh',
            'ng',
            'ch',
            'chh',
            'j',
            'jh',
            'n',
            't',
            'th',
            'd',
            'dh',
            'n',
            't',
            'th',
            'd',
            'dh',
            'n',
            'p',
            'f',
            'b',
            'bh',
            'm',
            'j',
            'r',
            'l',
            'sh',
            'sh',
            's',
            'h',
            'r',
            'rh',
            'y',
            't',
        ),
    )
)
_COMMON_NAMES = {
    'জনাব': 'Janab',
    'মোঃ': 'Md.',
    'মো': 'Md.',
    'মোহাম্মদ': 'Mohammad',
    'মুহাম্মদ': 'Muhammad',
    'মোছাঃ': 'Mst.',
    'শ্রী': 'Sri',
    'শ্রীঃ': 'Sri',
    'আব্দুল': 'Abdul',
    'আবদুল': 'Abdul',
    'আব্দুর': 'Abdur',
    'আবদুর': 'Abdur',
    'আলম': 'Alam',
    'আলী': 'Ali',
    'আলি': 'Ali',
    'আহমেদ': 'Ahmed',
    'আহম্মেদ': 'Ahmed',
    'আক্তার': 'Akter',
    'ইসলাম': 'Islam',
    'উদ্দিন': 'Uddin',
    'উদ্দীন': 'Uddin',
    'বেগম': 'Begum',
    'মিয়া': 'Mia',
    'মিঞা': 'Mia',
    'রহমান': 'Rahman',
    'রহিম': 'Rahim',
    'হোসেন': 'Hossain',
    'হোসাইন': 'Hossain',
    'হক': 'Haque',
    'খান': 'Khan',
    'কামাল': 'Kamal',
    'জামাল': 'Jamal',
    'সাইফুল': 'Saiful',
    'সাজ্জাদ': 'Sajjad',
    'বিশ্বাস': 'Biswas',
    'সরকার': 'Sarkar',
}
_COMMON_NAMES = {unicodedata.normalize('NFC', key): value for key, value in _COMMON_NAMES.items()}
_POLICE_RANKS = {
    'কনস্টেবল': 'Constable',
    'পুলিশকনস্টেবল': 'Constable',
    'নায়েক': 'Nayek',
    'নায়েক': 'Nayek',
    'এএসআই': 'Assistant Sub Inspector',
    'সহকারীউপপরিদর্শক': 'Assistant Sub Inspector',
    'এটিএসআই': 'Assistant Town Sub Inspector',
    'এসআই': 'Sub Inspector',
    'উপপরিদর্শক': 'Sub Inspector',
    'সার্জেন্ট': 'Sergeant',
    'ইন্সপেক্টর': 'Inspector',
    'ইনস্পেক্টর': 'Inspector',
    'পুলিশপরিদর্শক': 'Inspector',
    'পরিদর্শক': 'Inspector',
}
_POLICE_RANKS = {unicodedata.normalize('NFC', key): value for key, value in _POLICE_RANKS.items()}


def has_bangla(value):
    return bool(_BENGALI.search(value or ''))


def latin_digits(value):
    return (value or '').translate(_DIGITS)


def column_key(value):
    normalized = unicodedata.normalize('NFC', latin_digits(value)).casefold()
    return ''.join(
        char
        for char in normalized
        if char.isalnum() or (_BENGALI.fullmatch(char) and unicodedata.category(char).startswith('M'))
    )


def police_rank_name(value):
    return _POLICE_RANKS.get(column_key(value), value)


def _romanize_word(match):
    word = match.group()
    if word in _COMMON_NAMES:
        return _COMMON_NAMES[word]
    word = word.replace('য়', 'য়').replace('ড়', 'ড়').replace('ঢ়', 'ঢ়')
    pieces = []
    for index, letter in enumerate(word):
        following = word[index + 1 : index + 2]
        previous = word[index - 1 : index]
        if letter in _CONSONANTS:
            pieces.append('y' if letter == 'য' and previous == '্' else _CONSONANTS[letter])
            if following and following not in _SIGNS and following != '্':
                pieces.append('o')
        elif letter != '্':
            pieces.append(
                _VOWELS.get(letter, _SIGNS.get(letter, {'ং': 'ng', 'ঁ': 'n', 'ঃ': 'h'}.get(letter, letter)))
            )
    spelling = ''.join(pieces)
    return spelling[:1].upper() + spelling[1:]


def transliterate_name(value):
    """Suggest a Latin spelling while retaining unmapped characters for review."""
    source = unicodedata.normalize('NFC', latin_digits(value)).replace('\u200c', '').replace('\u200d', '')
    return re.sub(r'\.{2,}', '.', _BENGALI.sub(_romanize_word, source)).strip()


def imported_english_name(source_name, source_bangla, existing_name=''):
    """Keep an existing Latin name when the upload supplies a generated suggestion."""
    if existing_name and not has_bangla(existing_name) and source_bangla:
        if source_name == transliterate_name(source_bangla):
            return existing_name
    return source_name
