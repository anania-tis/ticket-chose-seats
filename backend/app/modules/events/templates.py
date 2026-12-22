"""Public event layout templates used by the admin and seating map."""

EVENT_TEMPLATES = [
    {
        "key": "classic-seating",
        "name": "Auditório clássico",
        "category": "multi-purpose",
        "description": "Mapa tradicional organizado por sectores e filas.",
        "map_type": "classic",
    },
    {
        "key": "basketball-arena",
        "name": "Arena de basquetebol",
        "category": "basketball",
        "description": "Quadra central com bancadas em anel e sectores premium.",
        "map_type": "basketball",
    },
    {
        "key": "stadium-bowl",
        "name": "Estádio bowl",
        "category": "stadium",
        "description": "Infraestrutura circular para estádios e grandes eventos.",
        "map_type": "stadium",
    },
    {
        "key": "compact-pavilion",
        "name": "Pavilhão compacto",
        "category": "sports",
        "description": "Configuração compacta para pavilhões e competições indoor.",
        "map_type": "stadium",
    },
]
