"""Every issue code, with a one-line title and a longer explanation (used by `devcheck explain`)."""

CODES = {
    "E001": ("Invalid JSON", "The file could not be parsed. The message gives the line and column where the "
             "parser gave up; the real mistake is usually just before it: a trailing comma, a missing comma "
             "between two entries, or an unclosed quote or bracket."),
    "E002": ("Top level is not an object", "A config file must be one JSON object, { ... }, not an array, "
             "a string or a number."),
    "E003": ("File not readable", "The file does not exist, cannot be opened, or is not UTF-8 text."),
    "E010": ("device_type missing", "Every config names the kind of appliance it is for in \"device_type\". "
             "Without it there is no rule set to check against."),
    "E011": ("Unknown device type", "device_type names an appliance that has no rule file. "
             "`devcheck rules` lists the known types."),
    "E101": ("Required field missing", "A parameter the appliance cannot run without is not set."),
    "E102": ("Wrong type", "A value has the wrong JSON type, for example \"230\" (a string) where 230 (a "
             "number) is expected, or 1 where true is expected."),
    "E103": ("Wrong format", "A text value does not follow the required format, such as a model code or a "
             "semantic firmware version like 3.2.0."),
    "E201": ("Below minimum", "A number is smaller than the lowest value the appliance supports. Limits are "
             "inclusive: the minimum itself is allowed."),
    "E202": ("Above maximum", "A number is larger than the highest value the appliance supports. Limits are "
             "inclusive: the maximum itself is allowed."),
    "E203": ("Not an allowed value", "The value is not one of the options the appliance knows. Close "
             "misspellings get a suggestion."),
    "E301": ("Incompatible settings", "Two or more settings are each valid on their own but not together, "
             "for example the wool programme with a 1200 rpm spin. The hint names the rule."),
    "E302": ("Wrong supply for the market", "The voltage or frequency does not match the mains supply of the "
             "market the unit is configured for (220 to 240 V / 50 Hz in DE, FR and UK, 110 to 127 V / 60 Hz "
             "in the US)."),
    "E303": ("Power budget exceeded", "The heater plus the appliance's base load (motor, pumps, electronics) "
             "draws more power than voltage x maximum current can supply, so the fuse would trip."),
    "E304": ("Firmware too old for a feature", "A feature is switched on that the installed firmware does not "
             "support yet."),
    "E305": ("Firmware not supported", "The firmware is older than the oldest supported build for this model, "
             "or the build was withdrawn."),
    "W401": ("Unknown field", "The file contains a field the rule set does not know. It is ignored, which "
             "usually means a typo: the setting you meant is not being applied."),
    "W501": ("Firmware not verified", "The firmware catalog could not be consulted, so the firmware was not "
             "checked against it. The rest of the file was validated."),
    "W502": ("Model not in catalog", "The model code is not in the firmware catalog, so its firmware could "
             "not be checked."),
}
