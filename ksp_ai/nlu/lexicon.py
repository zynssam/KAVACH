"""
lexicon.py
----------
Static language resources: crime-type synonyms, domain abbreviations, and
relative date phrases. Keeping these as data (not scattered regexes) makes
the system easy to extend when new phrasing shows up in production.
"""

# Maps free-text phrasing -> canonical crime type as it exists in the dataset.
# Extend this list as officers use new phrasing; nothing here invents a type
# that isn't in the dataset -- unmapped phrases fall through to fuzzy matching.
CRIME_TYPE_SYNONYMS = {
    "theft": "Ordinary Theft",
    "thefts": "Ordinary Theft",
    "stolen": "Ordinary Theft",
    "burglary": "Ordinary Theft",
    "burglaries": "Ordinary Theft",
    "robbery": "Robbery",
    "robberies": "Robbery",
    "dacoity": "Robbery",
    "murder": "Murder",
    "homicide": "Murder",
    "killing": "Murder",
    "attempt to murder": "Attempted Murder",
    "attempted murder": "Attempted Murder",
    "chain snatching": "Chain Snatching",
    "snatching": "Chain Snatching",
    "kidnap": "Kidnap",
    "kidnapping": "Kidnap",
    "abduction": "Kidnap",
    "rape": "Rape",
    "sexual assault": "Rape",
    "assault": "Assault",
    "attack": "Assault",
    "bike theft": "2 wheeler theft",
    "two wheeler theft": "2 wheeler theft",
    "2-wheeler theft": "2 wheeler theft",
    "motorcycle theft": "2 wheeler theft",
    "scooter theft": "2 wheeler theft",
    "car theft": "4 Wheeler Theft",
    "four wheeler theft": "4 Wheeler Theft",
    "vehicle theft": "4 Wheeler Theft",  # refined further using vehicle-type entity if present
}

# Domain abbreviations expanded before further NLU processing.
ABBREVIATIONS = {
    "fir": "first information report",
    "ps": "police station",
    "io": "investigating officer",
    "bns": "bharatiya nyaya sanhita",
    "ipc": "indian penal code",
    "crime no": "case id",
    "crime no.": "case id",
    "crime number": "case id",
}

# Relative date phrases resolved at query time relative to "today" (or, in a
# historical dataset like this one, relative to the most recent record date).
RELATIVE_DATE_PHRASES = {
    "today", "yesterday", "this week", "last week",
    "this month", "last month", "this year", "last year",
}

# Common misspellings / phonetic variants of police station names seen in the
# dataset. Exact fixes are tried before falling back to fuzzy (difflib) match.
STATION_MISSPELLINGS = {
    "jaynagar": "Jayanagar",
    "jayanagara": "Jayanagar",
    "banashankary": "Banashankari",
    "banshankari": "Banashankari",
    "basavangudi": "Basavanagudi",
    "basavanagudi": "Basavanagudi",
    "jp nagar": "J P Nagar",
    "j.p. nagar": "J P Nagar",
    "kg nagar": "K G Nagar",
    "k.g. nagar": "K G Nagar",
    "ks layout": "K S Layout",
    "hanumanthanagar": "Hanumantha Nagar",
}
