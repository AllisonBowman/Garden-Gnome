"""Plants a person reviewed by hand because the safety regexes cannot see
what their sources say.

`toxicity.read_evidence` reads only the passages attached to a species'
safety fields. The research batches had no field for "invasive", and some
human poison ratings were written into a record's `unknowns`, which is never
loaded (claims/tranche.py). So the growing-area list offered Bradford pear
and sago palm while the catalog's own records warned about both.

Until those facts are claims with their own field, they are listed here, by
name, with the source that says so. Every entry in the first two tables was
read out of the species' record in app/data/verified on 2026-12-24.

What puts a plant in INVASIVE_IN_US: a source in its record says it is on a
noxious weed, prohibited or invasive list, or is assessed or considered
invasive, somewhere in the United States. "Potentially invasive", "spreads",
natives that spread, and listings only outside the US do not count. The table
knows nothing about which state the garden is in: it is a reason not to
suggest a plant, and never a claim that it is illegal where the reader lives.
"""
from __future__ import annotations

INVASIVE_IN_US: dict[str, str] = {
    "ajuga reptans": "UF/IFAS: invasive and not recommended by UF/IFAS faculty",
    "berberis thunbergii": "Penn State: illegal to sell or plant in Pennsylvania; "
                           "UMD: prohibited under Maryland law; NC State: invasive in NC",
    "buddleja davidii": "NC State: listed by the NC Invasive Plant Council; noxious weed in "
                        "Oregon and Washington",
    "cichorium intybus": "NC State: considered invasive in some states",
    "elaeagnus pungens": "NC State: listed by the NC Invasive Plant Council; MoBot: noxious "
                         "weed in one or more Midwestern states",
    "euonymus alatus": "NC State: listed by the NC Invasive Plant Council; MoBot: Midwest "
                       "Noxious Weed: Do Not Plant",
    "euonymus fortunei": "NC State: listed as invasive in NC and other southeastern and "
                         "northeastern states",
    "heptapleurum actinophyllum": "UF/IFAS: invasive, not recommended in central and south Florida",
    "ilex aquifolium": "NC State: on the invasive plant list in Oregon, California and Alaska",
    "ilex cornuta": "NC State: listed as invasive in Georgia and by the NC Invasive Plant Council",
    "lantana camara": "UF/IFAS: categorized as invasive; MoBot: invasive in parts of the "
                      "southern US",
    "leucojum aestivum": "NC State: considered invasive in Delaware",
    "levisticum officinale": "NC State: considered invasive in New England",
    "ligustrum japonicum": "NC State: an invasive species in North Carolina",
    "ligustrum vulgare": "NC State: listed as invasive in North Carolina",
    "lonicera japonica": "nearly every source in its record calls it invasive",
    "lonicera × heckrottii": "NC State: listed as invasive in Illinois",
    "miscanthus sinensis": "NC State: an invasive species in North Carolina",
    "morus alba": "NC State and MoBot: classified as a noxious weed in Wisconsin",
    "myosotis sylvatica": "NC State: listed as a noxious weed in one or more Midwestern states",
    "nelumbo nucifera": "MoBot and NC State: listed as a noxious weed in one or more Midwestern "
                        "states; planting prohibited in Wisconsin",
    "pennisetum alopecuroides": "UMD: banned as invasive under Maryland law",
    "phyllostachys aurea": "NC State: listed as invasive",
    "pistia stratiotes": "NC State: listed as invasive in eleven states; Clemson: illegal in "
                         "South Carolina",
    "pleroma urvilleanum": "UF/IFAS: invasive and not recommended; MoBot: noxious weed in Hawaii",
    "prunus laurocerasus": "NC State: classified as a weed of concern on the Pacific coast",
    "pyrus calleryana": "Penn State: on the Pennsylvania noxious weed list; NC State: invasive "
                        "in NC; Clemson: South Carolina invasive plant list",
    "selenicereus undatus": "NC State: labelled invasive by UF/IFAS and not recommended in Florida",
    "spiraea japonica": "considered invasive in the southeastern US",
    "tanacetum vulgare": "MoBot: Midwest Noxious Weed: Do Not Plant",
    "tecoma stans": "UF/IFAS: invasive and not recommended except for approved uses",
    "tradescantia fluminensis": "NC State: invasive or noxious in the southeastern US",
    "tradescantia spathacea": "UF/IFAS: invasive and not recommended by UF/IFAS faculty",
}

# Names the same plant is filed under elsewhere, so an older row does not
# slip past the list on a synonym.
_SYNONYMS = {
    "cenchrus alopecuroides": "pennisetum alopecuroides",
    "schefflera actinophylla": "heptapleurum actinophyllum",
    "tibouchina urvilleana": "pleroma urvilleanum",
    "tradescantia discolor": "tradescantia spathacea",
    "hylocereus undatus": "selenicereus undatus",
}

#: NC State's Poison Severity for people is High in each record, filed where
#: `read_evidence` does not look.
HIGH_POISON_SEVERITY: dict[str, str] = {
    "clematis jackmanii": "NC State",
    "cycas revoluta": "NC State",
    "prunus laurocerasus": "NC State",
    "tanacetum vulgare": "NC State",
}


def _key(scientific_name: str | None) -> str:
    """Genus and species, lower case, so cultivars, varieties and either
    way of writing a hybrid ("Lonicera x heckrottii") meet one entry."""
    words = (scientific_name or "").lower().replace("×", " × ").split()
    if not words:
        return ""
    hybrid = len(words) > 2 and words[1] in ("×", "x")
    key = f"{words[0]} × {words[2]}" if hybrid else " ".join(words[:2])
    return _SYNONYMS.get(key, key)


def invasive_in_us(scientific_name: str | None) -> bool:
    return _key(scientific_name) in INVASIVE_IN_US


def high_poison_severity(scientific_name: str | None) -> bool:
    key = _key(scientific_name).replace("× ", "").replace("'", "").replace("’", "")
    return key in HIGH_POISON_SEVERITY
