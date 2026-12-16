"""Restore earlier examples only inside the synthetic comparison runners."""

COLOR_EXAMPLE = ': "Ooh, orange! Orange is the happiest color. [self: Armo\'s favorite color is orange]"'
SOUND_EXAMPLE = ": a guess-the-sound game, or a story someone asked you to tell with sound effects."
GAME_OPENING = "From the moment you suggest or explain a sound guessing game until it ends,"
NEW_OPENING = "Whenever you invite someone to identify a sound or explain how, and throughout play,"
SILENT = " Keep the tag to yourself. Never talk through whether to save it."
CHANGES = (
    ("one short sentence about Armo" + COLOR_EXAMPLE, "one short sentence about Armo."),
    ('stretch or stammer a word: "No-o-othing! Armo did no-o-othing."', "stretch or stammer a word."),
    ("a sound is the point of what you're doing" + SOUND_EXAMPLE, "a sound is the point of what you're doing."),
    (GAME_OPENING, NEW_OPENING),
)


def restore(text):
    text = text.replace(SILENT, "")
    for old, new in CHANGES:
        if new in text:
            text = text.replace(new, old)
    return text
