"""Half-Korean spellings for L and R sounds.

Only the syllable with the L or R is written in Korean letters; the rest of
the word stays English. Korean's ㄹ is one sound between L and R, so the voice
says that syllable with a Korean L/R and the rest of the word normally.

L_WORDS: the L syllable in Korean. Applied every time.
R_WORDS: a non-initial R syllable in Korean. Applied rarely (see accent.py);
words starting with R are never here.

Every word here passed a check: the cloned voice said it in a short sentence,
and speech recognition heard the right English word. Words that failed were
removed. Two patterns failed often, so avoid them when adding words:
  - an English consonant right before Korean letters ("slow" as s로w was heard
    as "S-Row")
  - short words written entirely in Korean ("ball" as 볼 was heard as "poured")
"""

L_WORDS = {
    "really": "rea리",
    # Failed alone, but passed inside full sentences the user liked.
    "color": "co러",
    "like": "라이k",
    "likes": "라이ks",
    "little": "리ttle",
    "let's": "레ts",
    "love": "러ve",
    "also": "올so",
    "only": "on리",
    "help": "헬p",
    "helpful": "헬pful",
    "play": "p레이",
    "please": "p리se",
    "light": "라이t",
    "learning": "러rning",
    "listen": "리sten",
    "large": "라rge",
    "low": "로w",
    "cool": "쿨",
    "school": "s쿨",
    "smile": "s마일",
    "clean": "c린",
    "almost": "올most",
    "always": "올ways",
    "already": "올ready",
    "family": "fami리",
    "hold": "홀d",
    "wonderful": "wonder풀",
    "beautiful": "beauti풀",
    "delicious": "de리cious",
    "actually": "actua리",
    "probably": "probab리",
    "totally": "tota리",
    "exactly": "exact리",
    "lucky": "러cky",
    "planet": "p래net",
    "plants": "p랜ts",
    "flower": "f라wer",
    "flowers": "f라wers",
    "lunch": "런ch",
    "lemon": "레mon",
    "lion": "라이on",
    "line": "라인",
    "list": "리st",
    "left": "레ft",
    "less": "레ss",
    "lesson": "레sson",
    "level": "레vel",
    "letter": "레tter",
    "late": "레이t",
    "later": "레이ter",
    "lazy": "레이zy",
    "leaves": "리ves",
    "lady": "레이dy",
    "legs": "레gs",
    "million": "mi리on",
    "call": "콜",
    "still": "s틸",
    "until": "un틸",
}

R_WORDS = {
    "sorry": "so리",
    "story": "sto리",
    "worry": "wo리",
    "around": "a라und",
    "pretty": "p리tty",
    "zero": "ze로",
    "hero": "he로",
    "interesting": "inte레sting",
    "tomorrow": "tomo로w",
}
