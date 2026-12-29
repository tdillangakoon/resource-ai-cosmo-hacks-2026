CATEGORIES = [
    "appliances", "bags", "bamboo_cane", "banana_fibre", "books", "broken_furniture",
    "building_materials", "calculators", "clothing", "coconut_husks", "coconut_shells",
    "computer_accessories", "electronics", "fabric_offcuts", "footwear", "furniture",
    "glass", "kitchen", "lab", "metal_scraps", "music", "old_tyres", "paddy_straw",
    "paper_cardboard", "plastics", "sports", "stationery", "tools", "toys", "uniforms",
    "wood", "other",
]  # fmt: skip

# Placeholder replacement prices (LKR), used only when a listing has no unit price.
REFERENCE_PRICE_LKR = {c: 0 for c in CATEGORIES} | {
    "appliances": 4500, "electronics": 6000, "furniture": 12000, "books": 2500,
    "stationery": 1500, "clothing": 3000, "uniforms": 2500, "sports": 2500,
    "kitchen": 3000, "tools": 3500, "lab": 3000, "toys": 1500, "music": 15000,
}  # fmt: skip
