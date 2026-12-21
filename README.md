# Farmer's Paradise

A marketplace where local farmers and producers sell their products to members.
Built with **Flask (Python)**, **SQLite**, **HTML/CSS** and **JavaScript**, following the Figma design from Assessment 1.

## How to run (Windows)

```
python -m venv venv
venv\Scripts\activate          (Mac/Linux: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

The database (`marketplace.db`) is created automatically the first time, with demo data.
To reset it: delete `marketplace.db` and run `python app.py` again.

## Demo accounts (password for all: `password123`)

| Role        | Email               | Notes                             |
|-------------|---------------------|-----------------------------------|
| Member      | elynn@fp.com        | Has orders, favourites            |
| Member      | oscar@fp.com        | Blocked by the admin (can't log in) |
| Producer    | olivegrove@fp.com   | Olive Grove Estate, 5 pending orders |
| Producer    | greenvalley@fp.com  | Green Valley Farm                 |
| Transporter | nikos@fp.com        | Nikos Papas                       |
| Admin       | admin@fp.com        |                                   |

## Project structure

```
app.py               Flask routes, login + role checks, CSRF check, database functions
seed.py              Demo data (same farms and products as the Figma design)
schema.sql           Database tables
templates/           HTML pages (Jinja2). base.html = shared layout, _ui.html = reusable parts
static/css/style.css Responsive styles (mobile first: phone, tablet 600px+, desktop 900px+)
static/js/main.js    Form checks, add to cart, favourites, tabs, photo preview, password eye
static/js/map.js     Farm map (Leaflet + OpenStreetMap), filter, sort by distance
static/images/       Photos (see list below)
static/uploads/      Product / farm photos uploaded by producers
```

## Order flow

pending (member orders) → ready (producer) → picked up → delivered (transporter)

## Security

- Passwords are hashed (Werkzeug `generate_password_hash`, scrypt), never stored as text.
- All SQL uses `?` parameters, so SQL injection is not possible.
- Every page checks the login and the role (`@login_required("producer")` ...); a producer can only edit their own products.
- Every form has a CSRF token.
- Uploaded files are checked (type, real image content, max 3 MB) and saved with a random name.
- Blocked users can't log in.

## Photos

If a photo is missing, a grey placeholder is shown. Photos are exported from the Figma design
(originally from Pexels / Unsplash). File names:

```
static/images/banner.jpg   (tractor banner on the home page)
static/images/login.jpg    (farm photo on the desktop login page)
static/images/categories/honey.jpg
static/images/categories/eggs.jpg
static/images/categories/milk.jpg
static/images/categories/cheese.jpg
static/images/categories/vegetables.jpg
static/images/categories/fruits.jpg
static/images/categories/olive-oil.jpg
static/images/categories/mushrooms.jpg
static/images/farms/olive-grove-estate.jpg
static/images/farms/green-valley-farm.jpg
static/images/farms/forest-farm.jpg
static/images/farms/sunny-orchard.jpg
static/images/farms/golden-hive.jpg
static/images/farms/little-hen-farm.jpg
static/images/farms/mountain-dairy.jpg
static/images/products/extra-virgin-olive-oil-1l.jpg
static/images/products/olive-oil-5l.jpg
static/images/products/kalamata-olives-500g.jpg
static/images/products/green-olives-500g.jpg
static/images/products/radishes.jpg
static/images/products/carrots.jpg
static/images/products/peppers.jpg
static/images/products/cucumbers.jpg
static/images/products/mushrooms.jpg
static/images/products/cherries.jpg
static/images/products/pomegranates.jpg
static/images/products/honey-with-walnuts.jpg
static/images/products/thyme-honey.jpg
static/images/products/honeycomb.jpg
static/images/products/raw-wildflower-honey.jpg
static/images/products/free-range-eggs-12.jpg
static/images/products/fresh-milk.jpg
static/images/products/graviera-cheese.jpg
static/images/products/flower-honey.jpg
static/images/products/yogurt-with-honey.jpg
```
