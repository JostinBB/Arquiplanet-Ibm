WORK_CLASSIFICATIONS = {
    "preliminares": ("OBRAS PRELIMINARES", "PRE"),
    "drenes_subdrenes": ("DRENES Y SUBDRENES", "DRE"),
    "hidrosanitarias": ("OBRAS HIDROSANITARIAS", "HID"),
    "cimentacion": ("CIMENTACIÓN", "CIM"),
    "estructura_metalica": ("ESTRUCTURA METÁLICA", "MET"),
    "mamposteria": ("MAMPOSTERÍA", "MAM"),
    "acabados": ("ACABADOS", "ACA"),
    "electrico": ("SISTEMA ELÉCTRICO", "ELE"),
    "exteriores": ("EXTERIORES", "EXT"),
}


def classification_label(key: str) -> str:
    return WORK_CLASSIFICATIONS[key][0]
