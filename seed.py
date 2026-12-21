"""
Demo data for Farmer's Paradise.
The farms, products and people are the same as in the Figma design,
so the screenshots of the website match the design.
All demo accounts use the password: password123
"""

from werkzeug.security import generate_password_hash

PASSWORD = generate_password_hash("password123")


def slug(text):
    """'Olive Grove Estate' -> 'olive-grove-estate' (used for image file names)."""
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-").replace("--", "-")


# farm name, owner, email, specialty, location, lat, lng, description
FARMS = [
    ("Olive Grove Estate", "Yannis Petrou", "olivegrove@fp.com", "Extra virgin olive oil",
     "Markopoulo, Attica", 37.885, 23.930,
     "Family olive grove with 400 trees. Cold-pressed oil and olives from our own harvest."),
    ("Green Valley Farm", "Maria Kosta", "greenvalley@fp.com", "Vegetables",
     "Marathonas, Attica", 38.155, 23.963,
     "Seasonal vegetables grown without pesticides and picked the day before delivery."),
    ("Forest Farm", "Petros Alexiou", "forestfarm@fp.com", "Mushrooms",
     "Acharnes, Attica", 38.083, 23.733,
     "Mushrooms grown in our cool farm near Mount Parnitha."),
    ("Sunny Orchard", "Anna Georgiou", "sunnyorchard@fp.com", "Fruits",
     "Megara, Attica", 38.000, 23.345,
     "Cherries, pomegranates and other fruit from our orchard."),
    ("Golden Hive", "Giorgos Pappas", "goldenhive@fp.com", "Honey",
     "Keratea, Attica", 37.800, 23.977,
     "Small beekeepers making thyme and wildflower honey."),
    ("Little Hen Farm", "Sofia Nikolaou", "littlehen@fp.com", "Eggs",
     "Koropi, Attica", 37.900, 23.873,
     "Free-range hens that spend the day outside."),
    ("Mountain Dairy", "Kostas Dimou", "mountaindairy@fp.com", "Milk and cheese",
     "Penteli, Attica", 38.050, 23.866,
     "Fresh milk, yogurt and cheese from our own goats and cows."),
]

# farm, product, category, price, unit, stock
PRODUCTS = [
    ("Olive Grove Estate", "Extra virgin olive oil (1L)", "Olive oil", 9.00, "L", 40),
    ("Olive Grove Estate", "Olive oil (5L)", "Olive oil", 40.00, "can", 10),
    ("Olive Grove Estate", "Kalamata olives (500g)", "Olive oil", 6.00, "pack", 25),
    ("Olive Grove Estate", "Green olives (500g)", "Olive oil", 5.50, "pack", 0),
    ("Green Valley Farm", "Radishes", "Vegetables", 2.50, "bunch", 30),
    ("Green Valley Farm", "Carrots", "Vegetables", 1.50, "kg", 50),
    ("Green Valley Farm", "Peppers", "Vegetables", 3.20, "kg", 30),
    ("Green Valley Farm", "Cucumbers", "Vegetables", 1.80, "kg", 40),
    ("Forest Farm", "Mushrooms", "Mushrooms", 6.00, "kg", 20),
    ("Sunny Orchard", "Cherries", "Fruits", 4.50, "kg", 25),
    ("Sunny Orchard", "Pomegranates", "Fruits", 0.90, "piece", 60),
    ("Sunny Orchard", "Honey with walnuts", "Honey", 9.00, "jar", 15),
    ("Golden Hive", "Thyme honey", "Honey", 8.00, "jar", 30),
    ("Golden Hive", "Honeycomb", "Honey", 12.00, "piece", 10),
    ("Golden Hive", "Raw wildflower honey", "Honey", 10.00, "jar", 20),
    ("Little Hen Farm", "Free-range eggs (12)", "Eggs", 3.80, "box", 40),
    ("Mountain Dairy", "Fresh milk", "Milk", 1.80, "L", 30),
    ("Mountain Dairy", "Graviera cheese", "Cheese", 14.00, "kg", 12),
    ("Mountain Dairy", "Flower honey", "Honey", 7.50, "jar", 15),
    ("Mountain Dairy", "Yogurt with honey", "Milk", 4.50, "pot", 20),
]

# name, email, address, blocked
MEMBERS = [
    ("Elynn Lee", "elynn@fp.com", "12 Kifisias Ave, Kifisia", 0),
    ("Oscar Dum", "oscar@fp.com", "5 Ermou St, Marousi", 1),
    ("Carlo Emilion", "carlo@fp.com", "20 Pentelis St, Chalandri", 0),
    ("Daniel Jay Park", "daniel@fp.com", "8 Lazaraki St, Glyfada", 0),
    ("Mark Rojas", "mark@fp.com", "3 Solonos St, Athens", 0),
    ("Helena Markou", "helena@fp.com", "14 Vas. Sofias, Athens", 0),
]


# shown first on the home page, like the Figma design
FRESH = ["Radishes", "Mushrooms", "Cherries", "Extra virgin olive oil (1L)",
         "Free-range eggs (12)", "Thyme honey", "Peppers", "Cucumbers"]


def seed(db):
    def add_user(name, email, role, **extra):
        cols = ["name", "email", "password_hash", "role"] + list(extra.keys())
        vals = [name, email, PASSWORD, role] + list(extra.values())
        sql = f"INSERT INTO users ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
        return db.execute(sql, vals).lastrowid

    add_user("Admin", "admin@fp.com", "admin")
    nikos = add_user("Nikos Papas", "nikos@fp.com", "transporter")
    add_user("Maria K.", "mariak@fp.com", "transporter")

    farm_id = {}
    for farm, owner, email, specialty, location, lat, lng, desc in FARMS:
        farm_id[farm] = add_user(owner, email, "producer", farm_name=farm, specialty=specialty,
                                 location=location, lat=lat, lng=lng, description=desc,
                                 image=f"images/farms/{slug(farm)}.jpg")

    member_id = {}
    for name, email, address, blocked in MEMBERS:
        member_id[name] = add_user(name, email, "member", address=address, blocked=blocked)

    product_id = {}
    for i, (farm, name, cat, price, unit, stock) in enumerate(PRODUCTS):
        product_id[name] = db.execute(
            "INSERT INTO products (producer_id, name, category, price, unit, stock, image, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', ?))",
            (farm_id[farm], name, cat, price, unit, stock, f"images/products/{slug(name)}.jpg",
             f"-{FRESH.index(name)} minutes" if name in FRESH else f"-{i + 1} days")).lastrowid

    def add_order(member, farm, items, status, days_ago, transporter=None):
        total = sum(q * p for _, q, p in items)
        oid = db.execute(
            "INSERT INTO orders (member_id, producer_id, transporter_id, status, address, total, created_at) "
            "VALUES (?, ?, ?, ?, (SELECT address FROM users WHERE id = ?), ?, datetime('now', ?))",
            (member_id[member], farm_id[farm], transporter, status, member_id[member], total,
             f"-{days_ago} days")).lastrowid
        for name, qty, price in items:
            db.execute("INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                       (oid, product_id[name], qty, price))

    oil, olives = "Extra virgin olive oil (1L)", "Kalamata olives (500g)"
    # pending orders for Olive Grove Estate (producer dashboard)
    add_order("Elynn Lee", "Olive Grove Estate", [(oil, 2, 9.00)], "pending", 0)
    add_order("Oscar Dum", "Olive Grove Estate", [(olives, 1, 6.00)], "pending", 0)
    add_order("Carlo Emilion", "Olive Grove Estate", [(oil, 3, 9.00)], "pending", 1)
    add_order("Daniel Jay Park", "Olive Grove Estate", [(oil, 1, 9.00)], "pending", 2)
    add_order("Mark Rojas", "Olive Grove Estate", [(olives, 2, 6.00)], "pending", 3)
    # orders in other states (member orders + transporter page)
    add_order("Elynn Lee", "Green Valley Farm", [("Carrots", 1, 1.50), ("Radishes", 1, 2.50)], "ready", 1)
    add_order("Oscar Dum", "Olive Grove Estate", [(olives, 1, 6.00)], "ready", 1)
    add_order("Elynn Lee", "Golden Hive", [("Thyme honey", 1, 8.00)], "picked_up", 5, nikos)
    add_order("Elynn Lee", "Forest Farm", [("Mushrooms", 1, 6.00)], "delivered", 9, nikos)
    add_order("Carlo Emilion", "Olive Grove Estate", [(oil, 3, 9.00)], "delivered", 12, nikos)
    add_order("Helena Markou", "Olive Grove Estate", [(oil, 1, 9.00)], "delivered", 6, nikos)
    add_order("Daniel Jay Park", "Olive Grove Estate", [(olives, 1, 6.00)], "delivered", 10, nikos)

    reviews = [
        ("Helena Markou", "Olive Grove Estate", 5, "Amazing oil, very fresh. Will order again!", 3),
        ("Daniel Jay Park", "Olive Grove Estate", 4, "Tasty olives, but delivery was a bit late.", 7),
        ("Carlo Emilion", "Olive Grove Estate", 5, "Best olive oil I have tried.", 10),
        ("Elynn Lee", "Forest Farm", 5, "Fresh mushrooms, great for risotto.", 8),
    ]
    for member, farm, rating, comment, days in reviews:
        db.execute("INSERT INTO reviews (member_id, producer_id, rating, comment, created_at) "
                   "VALUES (?, ?, ?, ?, datetime('now', ?))",
                   (member_id[member], farm_id[farm], rating, comment, f"-{days} days"))

    for farm in ["Olive Grove Estate", "Green Valley Farm", "Golden Hive", "Forest Farm"]:
        db.execute("INSERT INTO favourites (member_id, producer_id) VALUES (?, ?)",
                   (member_id["Elynn Lee"], farm_id[farm]))
