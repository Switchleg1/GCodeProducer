"""Shared input-control constants."""

WARNING_COLOUR = "#e8890c"   # orange: a value that is valid but changed or limited where it is used
WARNING_TIP_SEPARATOR = "\n\n"
NUMBER_LIMIT = 1e6           # default range of a number box without explicit limits
INTEGER_LIMIT = 2**31 - 1
COLOR_FALLBACK = "#808080"   # shown for a stored colour that cannot be read
COLOR_BUTTON_STYLE = "QPushButton {{ background-color: {color}; color: {text}; border: 1px solid #555; padding: 3px 8px; }}"
