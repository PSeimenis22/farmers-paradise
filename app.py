"""
Farmer's Paradise - a farmer/producer marketplace
Flask + SQLite

Roles: member, producer, transporter, admin
Run:   python app.py   then open http://127.0.0.1:5000
"""

import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timedelta
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, g, jsonify, abort)
from markupsafe import Markup
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from seed import seed

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key")
app.config["SESSION_COOKIE_HTTPONLY"] = True      # JavaScript can't read the session cookie
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024  # max upload size: 3 MB

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "marketplace.db")
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")

CATEGORIES = ["Honey", "Eggs", "Milk", "Cheese", "Vegetables", "Fruits", "Olive oil", "Mushrooms", "Other"]
UNITS = ["kg", "piece", "bunch", "jar", "L", "box", "pack", "pot", "can"]
ACTIVE = ("pending", "ready", "picked_up")



# Database helpers


def get_db():
    """One database connection per request."""
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row          
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=(), one=False):
    """Run a SELECT. Values are always passed as ? parameters -> no SQL injection."""
    rows = get_db().execute(sql, params).fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, params=()):
    """Run INSERT / UPDATE / DELETE and save."""
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur.lastrowid


def init_db():
    db = sqlite3.connect(DATABASE)
    with open(os.path.join(BASE_DIR, "schema.sql")) as f:
        db.executescript(f.read())
    seed(db)
    db.commit()
    db.close()
    print("Database created with demo data.")



# Template helpers (filters)


def to_datetime(value):
    return datetime.strptime(value[:19], "%Y-%m-%d %H:%M:%S")


@app.template_filter("nice_date")
def nice_date(value):
    """'Today', 'Yesterday' or '12 Nov'."""
    day = to_datetime(value).date()
    today = datetime.utcnow().date()
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    return f"{day.day} {day.strftime('%b')}"


@app.template_filter("ago")
def ago(value):
    """'3 days ago', '1 week ago' ..."""
    days = (datetime.utcnow() - to_datetime(value)).days
    if days < 1:
        return "Today"
    if days < 7:
        return f"{days} day{'s' if days > 1 else ''} ago"
    weeks = days // 7
    if weeks < 5:
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    return nice_date(value)


@app.template_filter("money")
def money(value):
    return f"€{value:.2f}"


@app.template_filter("initials")
def initials(name):
    return "".join(part[0] for part in (name or "?").split()[:2]).upper()


@app.template_test("existing_image")
def find_image(path):
    """Find the photo even if it was saved as .png / .jpeg / .webp instead of .jpg."""
    if not path:
        return None
    base = os.path.splitext(path)[0]
    for ext in (os.path.splitext(path)[1], ".jpg", ".jpeg", ".png", ".webp"):
        if os.path.exists(os.path.join(STATIC_DIR, base + ext)):
            return base + ext
    return None


@app.template_test("existing_image")
def existing_image(path):
    return find_image(path) is not None


@app.template_filter("img")
def img(path):
    """URL of an image in /static, or the grey placeholder if the file is missing."""
    found = find_image(path)
    if found:
        return url_for("static", filename=found)
    return url_for("static", filename="images/placeholder.svg")



# Security: login, roles and CSRF protection


def current_user():
    if "user_id" not in session:
        return None
    if "user" not in g:
        g.user = query("SELECT * FROM users WHERE id = ?", (session["user_id"],), one=True)
    return g.user


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


@app.before_request
def check_csrf():
    """Every POST must send the secret token from the session.
    This stops other websites from sending forms in the user's name (CSRF)."""
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not sent or sent != session.get("csrf_token"):
            abort(400)


@app.context_processor
def inject_globals():
    """Variables available in every template."""
    basket = session.get("basket", {})
    return {
        "user": current_user(),
        "basket_count": sum(basket.values()),
        "csrf_token": csrf_token,
        "csrf_field": lambda: Markup(f'<input type="hidden" name="csrf_token" value="{csrf_token()}">'),
        "categories": CATEGORIES,
    }


def login_required(*roles):
    """Decorator: the user must be logged in, not blocked, and have one of the roles."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                flash("Please log in first.", "error")
                return redirect(url_for("login", next=request.path))
            if user["blocked"]:
                session.clear()
                flash("Your account has been blocked.", "error")
                return redirect(url_for("login"))
            if roles and user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


HOME_PAGE = {"member": "home", "producer": "producer_dashboard",
             "transporter": "deliveries", "admin": "admin_users"}



# Image upload


def is_image(file):
    """Check the first bytes of the file, not just the name (a .jpg could be anything)."""
    head = file.stream.read(12)
    file.stream.seek(0)
    return (head.startswith(b"\xff\xd8\xff")                     # JPEG
            or head.startswith(b"\x89PNG")                        # PNG
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))  # WEBP


def save_image(field):
    """Save an uploaded photo to static/uploads. Returns the path, None, or False if invalid."""
    file = request.files.get(field)
    if not file or not file.filename:
        return None
    ext = os.path.splitext(secure_filename(file.filename))[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp") or not is_image(file):
        return False
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    name = uuid.uuid4().hex + ext          # random name so files never overwrite each other
    file.save(os.path.join(UPLOAD_DIR, name))
    return "uploads/" + name


@app.errorhandler(413)
def too_large(e):
    flash("The photo is too big (max 3 MB).", "error")
    return redirect(request.referrer or url_for("index"))



# Authentication


@app.route("/")
def index():
    user = current_user()
    if user is None:
        return redirect(url_for("login"))
    return redirect(url_for(HOME_PAGE[user["role"]]))


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("index"))
    form = request.form
    if request.method == "POST":
        name = form.get("name", "").strip()
        email = form.get("email", "").strip().lower()
        password = form.get("password", "")
        role = form.get("role", "member")
        farm_name = form.get("farm_name", "").strip()
        location = form.get("location", "").strip()

        errors = []
        if not name or "@" not in email:
            errors.append("Please enter your name and a valid email.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if role not in ("member", "producer"):   # nobody can register as admin
            errors.append("Invalid account type.")
        if role == "producer" and (not farm_name or not location):
            errors.append("Producers must enter a farm name and location.")
        try:
            lat = float(form["lat"]) if form.get("lat") else None
            lng = float(form["lng"]) if form.get("lng") else None
        except ValueError:
            lat = lng = None
            errors.append("Latitude and longitude must be numbers.")
        if query("SELECT id FROM users WHERE email = ?", (email,), one=True):
            errors.append("This email is already registered.")

        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("register.html", form=form)

        execute("INSERT INTO users (name, email, password_hash, role, farm_name, location, lat, lng) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (name, email, generate_password_hash(password), role,
                 farm_name or None, location or None, lat, lng))
        flash("Account created. You can now log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html", form={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user() and request.method == "GET":
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)

        # same message for wrong email OR wrong password, so attackers can't guess emails
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Wrong email or password.", "error")
            return render_template("login.html", email=email)
        if user["blocked"]:
            flash("Your account has been blocked. Please contact the administrator.", "error")
            return render_template("login.html", email=email)

        session.clear()                 # new session after login
        session["user_id"] = user["id"]
        next_page = request.args.get("next", "")
        if next_page.startswith("/") and not next_page.startswith("//"):
            return redirect(next_page)
        return redirect(url_for(HOME_PAGE[user["role"]]))
    return render_template("login.html", email="")


@app.route("/forgot-password")
def forgot_password():
    return render_template("forgot.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("login"))



# Shared: profile and account settings


@app.route("/profile")
@login_required()
def profile():
    return render_template("profile.html")


@app.route("/settings", methods=["GET", "POST"])
@login_required()
def settings():
    user = current_user()
    if request.method == "POST":
        if request.form.get("action") == "password":
            current = request.form.get("current_password", "")
            new = request.form.get("new_password", "")
            if not check_password_hash(user["password_hash"], current):
                flash("Your current password is wrong.", "error")
            elif len(new) < 8:
                flash("The new password must be at least 8 characters.", "error")
            else:
                execute("UPDATE users SET password_hash = ? WHERE id = ?",
                        (generate_password_hash(new), user["id"]))
                flash("Password changed.", "success")
            return redirect(url_for("settings"))

        # profile details
        name = request.form.get("name", "").strip()
        if not name:
            flash("Name can't be empty.", "error")
            return redirect(url_for("settings"))
        execute("UPDATE users SET name = ?, address = ? WHERE id = ?",
                (name, request.form.get("address", "").strip() or None, user["id"]))

        if user["role"] == "producer":
            try:
                lat = float(request.form["lat"]) if request.form.get("lat") else None
                lng = float(request.form["lng"]) if request.form.get("lng") else None
            except ValueError:
                flash("Latitude and longitude must be numbers.", "error")
                return redirect(url_for("settings"))
            photo = save_image("photo")
            if photo is False:
                flash("Please upload a JPG, PNG or WEBP image.", "error")
                return redirect(url_for("settings"))
            execute("UPDATE users SET farm_name = ?, specialty = ?, description = ?, location = ?, "
                    "lat = ?, lng = ?, image = COALESCE(?, image) WHERE id = ?",
                    (request.form.get("farm_name", "").strip() or user["farm_name"],
                     request.form.get("specialty", "").strip(),
                     request.form.get("description", "").strip(),
                     request.form.get("location", "").strip(), lat, lng, photo, user["id"]))
        flash("Your details were saved.", "success")
        return redirect(url_for("settings"))
    return render_template("settings.html")



# Member: home, search, map, farm page


PRODUCT_SQL = ("SELECT p.*, u.farm_name FROM products p JOIN users u ON p.producer_id = u.id "
               "WHERE u.blocked = 0 ")

FARM_SQL = ("SELECT u.*, ROUND(AVG(r.rating), 1) AS rating, COUNT(r.id) AS reviews "
            "FROM users u LEFT JOIN reviews r ON r.producer_id = u.id "
            "WHERE u.role = 'producer' AND u.blocked = 0 ")


@app.route("/home")
@login_required("member")
def home():
    products = query(PRODUCT_SQL + "AND p.stock > 0 ORDER BY p.created_at DESC LIMIT 8")
    return render_template("home.html", products=products)


@app.route("/search")
@login_required("member")
def search():
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "all")          # all / products / farms
    category = request.args.get("category", "")
    sort = request.args.get("sort", "name")
    like = f"%{q}%"

    sql = PRODUCT_SQL + "AND (p.name LIKE ? OR p.category LIKE ? OR u.farm_name LIKE ?) "
    params = [like, like, like]
    if category in CATEGORIES:
        sql += "AND p.category = ? "
        params.append(category)
    
    order = {"name": "p.name", "price_low": "p.price ASC", "price_high": "p.price DESC"}
    products = query(sql + "ORDER BY " + order.get(sort, "p.name"), params)

    farms = query(FARM_SQL + "AND (u.farm_name LIKE ? OR u.specialty LIKE ? OR u.location LIKE ?) "
                  "GROUP BY u.id ORDER BY u.farm_name", (like, like, like))
    if category:
        farms = []
    if show == "products":
        farms = []
    elif show == "farms":
        products = []
    return render_template("search.html", q=q, show=show, category=category, sort=sort,
                           products=products, farms=farms)


@app.route("/map")
@login_required("member")
def farm_map():
    return render_template("map.html")


@app.route("/api/farms")
@login_required("member")
def api_farms():
    """JSON list of farms for map.js."""
    farms = query(FARM_SQL + "AND u.lat IS NOT NULL GROUP BY u.id")
    result = []
    for f in farms:
        cats = query("SELECT DISTINCT category FROM products WHERE producer_id = ?", (f["id"],))
        result.append({
            "id": f["id"], "name": f["farm_name"], "specialty": f["specialty"] or "",
            "location": f["location"], "lat": f["lat"], "lng": f["lng"],
            "rating": f["rating"], "reviews": f["reviews"],
            "categories": [c["category"] for c in cats],
            "image": img(f["image"]), "url": url_for("farm_page", farm_id=f["id"]),
        })
    return jsonify(result)


@app.route("/farm/<int:farm_id>")
@login_required("member")
def farm_page(farm_id):
    me = session["user_id"]
    farm = query(FARM_SQL + "AND u.id = ? GROUP BY u.id", (farm_id,), one=True)
    if farm is None or farm["id"] is None:
        abort(404)
    products = query("SELECT * FROM products WHERE producer_id = ? ORDER BY stock = 0, name", (farm_id,))
    reviews = query(
        "SELECT r.*, u.name, "
        "  (SELECT p.name FROM orders o JOIN order_items oi ON oi.order_id = o.id "
        "   JOIN products p ON p.id = oi.product_id "
        "   WHERE o.member_id = r.member_id AND o.producer_id = r.producer_id LIMIT 1) AS bought "
        "FROM reviews r JOIN users u ON r.member_id = u.id "
        "WHERE r.producer_id = ? ORDER BY r.created_at DESC", (farm_id,))
    is_fav = query("SELECT 1 FROM favourites WHERE member_id = ? AND producer_id = ?",
                   (me, farm_id), one=True) is not None
    ordered = query("SELECT 1 FROM orders WHERE member_id = ? AND producer_id = ?",
                    (me, farm_id), one=True) is not None
    reviewed = query("SELECT 1 FROM reviews WHERE member_id = ? AND producer_id = ?",
                     (me, farm_id), one=True) is not None
    return render_template("farm.html", farm=farm, products=products, reviews=reviews,
                           is_fav=is_fav, can_review=ordered and not reviewed,
                           ordered=ordered, tab=request.args.get("tab", "products"))


@app.route("/farm/<int:farm_id>/review", methods=["POST"])
@login_required("member")
def add_review(farm_id):
    me = session["user_id"]
    if not query("SELECT 1 FROM orders WHERE member_id = ? AND producer_id = ?", (me, farm_id), one=True):
        flash("You can only review farms you have ordered from.", "error")
        return redirect(url_for("farm_page", farm_id=farm_id, tab="reviews"))
    try:
        rating = int(request.form.get("rating", 0))
    except ValueError:
        rating = 0
    if not 1 <= rating <= 5:
        flash("Please choose from 1 to 5 stars.", "error")
        return redirect(url_for("farm_page", farm_id=farm_id, tab="reviews"))
    try:
        execute("INSERT INTO reviews (member_id, producer_id, rating, comment) VALUES (?, ?, ?, ?)",
                (me, farm_id, rating, request.form.get("comment", "").strip()[:500]))
        flash("Thank you for your review!", "success")
    except sqlite3.IntegrityError:
        flash("You have already reviewed this farm.", "error")
    return redirect(url_for("farm_page", farm_id=farm_id, tab="reviews"))



# Member: favourites


@app.route("/favourites")
@login_required("member")
def favourites():
    farms = query(FARM_SQL + "AND u.id IN (SELECT producer_id FROM favourites WHERE member_id = ?) "
                  "GROUP BY u.id ORDER BY u.farm_name", (session["user_id"],))
    return render_template("favourites.html", farms=farms)


@app.route("/favourites/<int:farm_id>/toggle", methods=["POST"])
@login_required("member")
def toggle_favourite(farm_id):
    me = session["user_id"]
    if query("SELECT 1 FROM favourites WHERE member_id = ? AND producer_id = ?", (me, farm_id), one=True):
        execute("DELETE FROM favourites WHERE member_id = ? AND producer_id = ?", (me, farm_id))
        is_fav = False
    else:
        if not query("SELECT 1 FROM users WHERE id = ? AND role = 'producer'", (farm_id,), one=True):
            abort(404)
        execute("INSERT INTO favourites (member_id, producer_id) VALUES (?, ?)", (me, farm_id))
        is_fav = True
    if request.headers.get("X-Requested-With") == "fetch":     # called by main.js
        return jsonify({"favourite": is_fav})
    return redirect(request.referrer or url_for("favourites"))



# Member: basket (kept in the session) and checkout


@app.route("/basket/add/<int:product_id>", methods=["POST"])
@login_required("member")
def basket_add(product_id):
    product = query(PRODUCT_SQL + "AND p.id = ?", (product_id,), one=True)
    if product is None:
        abort(404)
    try:
        qty = max(1, int(request.form.get("quantity", 1)))
    except ValueError:
        qty = 1
    basket = session.get("basket", {})
    new_qty = basket.get(str(product_id), 0) + qty
    if new_qty > product["stock"]:
        ok, message = False, ("Sorry, this product is out of stock." if product["stock"] == 0
                              else f"Sorry, only {product['stock']} left in stock.")
    else:
        basket[str(product_id)] = new_qty
        session["basket"] = basket
        ok, message = True, f"{product['name']} added to cart."

    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify({"ok": ok, "message": message, "count": sum(basket.values())})
    flash(message, "success" if ok else "error")
    return redirect(request.referrer or url_for("home"))


def basket_lines():
    """Products in the basket with their subtotals."""
    lines, total = [], 0
    for pid, qty in session.get("basket", {}).items():
        p = query(PRODUCT_SQL + "AND p.id = ?", (int(pid),), one=True)
        if p:
            subtotal = round(p["price"] * qty, 2)
            total += subtotal
            lines.append({"product": p, "qty": qty, "subtotal": subtotal})
    return lines, round(total, 2)


@app.route("/cart")
@login_required("member")
def cart():
    lines, total = basket_lines()
    return render_template("cart.html", lines=lines, total=total)


@app.route("/cart/update/<int:product_id>", methods=["POST"])
@login_required("member")
def cart_update(product_id):
    basket = session.get("basket", {})
    try:
        qty = int(request.form.get("quantity", 0))
    except ValueError:
        qty = 0
    product = query("SELECT stock FROM products WHERE id = ?", (product_id,), one=True)
    if qty <= 0 or product is None:
        basket.pop(str(product_id), None)
    else:
        basket[str(product_id)] = min(qty, product["stock"])
    session["basket"] = basket
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["POST"])
@login_required("member")
def checkout():
    lines, total = basket_lines()
    address = request.form.get("address", "").strip()
    if not lines:
        flash("Your cart is empty.", "error")
        return redirect(url_for("cart"))
    if len(address) < 5:
        flash("Please add a delivery address.", "error")
        return redirect(url_for("cart"))
    for line in lines:
        if line["qty"] > line["product"]["stock"]:
            flash(f"Not enough stock for {line['product']['name']}.", "error")
            return redirect(url_for("cart"))

    # one order per farm, so each producer only sees their own products
    by_farm = {}
    for line in lines:
        by_farm.setdefault(line["product"]["producer_id"], []).append(line)

    db = get_db()
    for farm_id, items in by_farm.items():
        cur = db.execute("INSERT INTO orders (member_id, producer_id, address, total) VALUES (?, ?, ?, ?)",
                         (session["user_id"], farm_id, address,
                          round(sum(i["subtotal"] for i in items), 2)))
        for i in items:
            db.execute("INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (?, ?, ?, ?)",
                       (cur.lastrowid, i["product"]["id"], i["qty"], i["product"]["price"]))
            db.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (i["qty"], i["product"]["id"]))
    # remember the address for next time
    db.execute("UPDATE users SET address = ? WHERE id = ?", (address, session["user_id"]))
    db.commit()       # everything saved together

    session["basket"] = {}
    flash(f"Order placed! You will pay {money(total)} on delivery.", "success")
    return redirect(url_for("my_orders"))


def item_summary(order_ids):
    """{order_id: '2 × Olive oil (1L), 1 × Carrots'}"""
    result = {}
    for oid in order_ids:
        rows = query("SELECT oi.quantity, p.name FROM order_items oi JOIN products p "
                     "ON oi.product_id = p.id WHERE oi.order_id = ?", (oid,))
        result[oid] = ", ".join(f"{r['quantity']} × {r['name']}" for r in rows)
    return result


@app.route("/orders")
@login_required("member")
def my_orders():
    show = request.args.get("show", "all")
    sql = ("SELECT o.*, u.farm_name, u.image AS farm_image, "
           "  (SELECT 1 FROM reviews r WHERE r.member_id = o.member_id AND r.producer_id = o.producer_id) AS reviewed "
           "FROM orders o JOIN users u ON o.producer_id = u.id WHERE o.member_id = ? ")
    if show == "active":
        sql += "AND o.status != 'delivered' "
    elif show == "past":
        sql += "AND o.status = 'delivered' "
    orders = query(sql + "ORDER BY o.created_at DESC, o.id DESC", (session["user_id"],))
    return render_template("orders.html", orders=orders, show=show,
                           items=item_summary([o["id"] for o in orders]))



# Producer


PERIODS = {"today": "date(o.created_at) = date('now')",
           "week": "o.created_at >= datetime('now', '-7 days')",
           "month": "o.created_at >= datetime('now', '-30 days')"}


@app.route("/producer")
@login_required("producer")
def producer_dashboard():
    me = session["user_id"]
    period = request.args.get("period", "today")
    in_period = PERIODS.get(period, PERIODS["today"])     # chosen from a fixed list

    stats = query(
        "SELECT "
        " SUM(status = 'pending') AS pending, "
        " SUM(status = 'pending' AND date(created_at) = date('now')) AS new_today, "
        " SUM(status = 'ready') AS ready "
        "FROM orders WHERE producer_id = ?", (me,), one=True)
    revenue = query(f"SELECT COALESCE(SUM(o.total), 0) AS total, COUNT(*) AS n FROM orders o "
                    f"WHERE o.producer_id = ? AND {in_period}", (me,), one=True)
    stock = query("SELECT COUNT(*) AS n, SUM(stock = 0) AS out FROM products WHERE producer_id = ?",
                  (me,), one=True)
    pending = query("SELECT o.*, u.name AS member_name FROM orders o JOIN users u ON o.member_id = u.id "
                    "WHERE o.producer_id = ? AND o.status = 'pending' ORDER BY o.created_at DESC", (me,))
    products = query("SELECT * FROM products WHERE producer_id = ? ORDER BY created_at LIMIT 4", (me,))
    return render_template("producer_dashboard.html", stats=stats, revenue=revenue, stock=stock,
                           pending=pending, products=products, period=period,
                           items=item_summary([o["id"] for o in pending]))


@app.route("/producer/products")
@login_required("producer")
def producer_products():
    products = query("SELECT * FROM products WHERE producer_id = ? ORDER BY created_at", (session["user_id"],))
    return render_template("producer_products.html", products=products)


def read_product_form():
    """Read and check the add/edit product form. Returns (data, errors)."""
    f = request.form
    data = {"name": f.get("name", "").strip(), "category": f.get("category", ""),
            "unit": f.get("unit", ""), "description": f.get("description", "").strip()}
    errors = []
    if not data["name"]:
        errors.append("Please enter a product name.")
    if data["category"] not in CATEGORIES:
        errors.append("Please choose a category.")
    if data["unit"] not in UNITS:
        errors.append("Please choose a unit.")
    try:
        data["price"] = round(float(f.get("price", "")), 2)
        if data["price"] <= 0:
            raise ValueError
    except ValueError:
        errors.append("Price must be a number above 0.")
    try:
        data["stock"] = int(f.get("stock") or 0) if f.get("in_stock") else 0
        if data["stock"] < 0:
            raise ValueError
    except ValueError:
        errors.append("Quantity must be a whole number.")
    data["image"] = save_image("photo")
    if data["image"] is False:
        errors.append("Please upload a JPG, PNG or WEBP image.")
    return data, errors


@app.route("/producer/products/new", methods=["GET", "POST"])
@login_required("producer")
def product_new():
    if request.method == "POST":
        data, errors = read_product_form()
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("product_form.html", product=request.form, editing=False, units=UNITS)
        execute("INSERT INTO products (producer_id, name, category, description, price, unit, stock, image) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (session["user_id"], data["name"], data["category"], data["description"],
                 data["price"], data["unit"], data["stock"], data["image"]))
        flash("Product added.", "success")
        return redirect(url_for("producer_products"))
    return render_template("product_form.html", product={"stock": 10}, editing=False, units=UNITS)


def own_product(product_id):
    """Authorisation: a producer can only change their OWN products."""
    product = query("SELECT * FROM products WHERE id = ? AND producer_id = ?",
                    (product_id, session["user_id"]), one=True)
    if product is None:
        abort(404)
    return product


@app.route("/producer/products/<int:product_id>/edit", methods=["GET", "POST"])
@login_required("producer")
def product_edit(product_id):
    product = own_product(product_id)
    if request.method == "POST":
        data, errors = read_product_form()
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("product_form.html", product=product, editing=True, units=UNITS)
        execute("UPDATE products SET name = ?, category = ?, description = ?, price = ?, unit = ?, "
                "stock = ?, image = COALESCE(?, image) WHERE id = ? AND producer_id = ?",
                (data["name"], data["category"], data["description"], data["price"], data["unit"],
                 data["stock"], data["image"], product_id, session["user_id"]))
        flash("Product saved.", "success")
        return redirect(url_for("producer_products"))
    return render_template("product_form.html", product=product, editing=True, units=UNITS)


@app.route("/producer/products/<int:product_id>/delete", methods=["POST"])
@login_required("producer")
def product_delete(product_id):
    own_product(product_id)
    if query("SELECT 1 FROM order_items WHERE product_id = ?", (product_id,), one=True):
        # keep it for the order history, just make it unavailable
        execute("UPDATE products SET stock = 0 WHERE id = ?", (product_id,))
        flash("This product is in past orders, so it was set to out of stock.", "success")
    else:
        execute("DELETE FROM products WHERE id = ?", (product_id,))
        flash("Product deleted.", "success")
    return redirect(url_for("producer_products"))


@app.route("/producer/orders")
@login_required("producer")
def producer_orders():
    show = request.args.get("show", "all")
    sql = ("SELECT o.*, u.name AS member_name FROM orders o JOIN users u ON o.member_id = u.id "
           "WHERE o.producer_id = ? ")
    if show == "pending":
        sql += "AND o.status = 'pending' "
    elif show == "completed":
        sql += "AND o.status != 'pending' "
    orders = query(sql + "ORDER BY o.created_at DESC, o.id DESC", (session["user_id"],))
    return render_template("producer_orders.html", orders=orders, show=show,
                           items=item_summary([o["id"] for o in orders]))


@app.route("/producer/orders/<int:order_id>/ready", methods=["POST"])
@login_required("producer")
def order_ready(order_id):
    # the WHERE makes sure it is this producer's order and it is still pending
    execute("UPDATE orders SET status = 'ready' WHERE id = ? AND producer_id = ? AND status = 'pending'",
            (order_id, session["user_id"]))
    flash(f"Order #{order_id} is ready for pickup.", "success")
    return redirect(request.referrer or url_for("producer_orders"))



# Transporter


DELIVERY_SQL = ("SELECT o.*, m.name AS member_name, p.farm_name, p.image AS farm_image, "
                "p.location AS farm_location FROM orders o "
                "JOIN users m ON o.member_id = m.id JOIN users p ON o.producer_id = p.id ")


@app.route("/deliveries")
@login_required("transporter")
def deliveries():
    me = session["user_id"]
    if request.args.get("view") == "history":
        orders = query(DELIVERY_SQL + "WHERE o.status = 'delivered' AND o.transporter_id = ? "
                       "ORDER BY o.created_at DESC", (me,))
        return render_template("deliveries.html", orders=orders, history=True,
                               items=item_summary([o["id"] for o in orders]))
    ready = query(DELIVERY_SQL + "WHERE o.status = 'ready' ORDER BY o.created_at", ())
    mine = query(DELIVERY_SQL + "WHERE o.status = 'picked_up' AND o.transporter_id = ? "
                 "ORDER BY o.created_at", (me,))
    orders = list(ready) + list(mine)
    return render_template("deliveries.html", orders=orders, history=False,
                           ready_count=len(ready), farms=len({o["producer_id"] for o in ready}),
                           on_way=len(mine), items=item_summary([o["id"] for o in orders]))


@app.route("/deliveries/<int:order_id>/pickup", methods=["POST"])
@login_required("transporter")
def order_pickup(order_id):
    execute("UPDATE orders SET status = 'picked_up', transporter_id = ? WHERE id = ? AND status = 'ready'",
            (session["user_id"], order_id))
    flash(f"Order #{order_id} picked up.", "success")
    return redirect(url_for("deliveries"))


@app.route("/deliveries/<int:order_id>/deliver", methods=["POST"])
@login_required("transporter")
def order_deliver(order_id):
    execute("UPDATE orders SET status = 'delivered' "
            "WHERE id = ? AND status = 'picked_up' AND transporter_id = ?", (order_id, session["user_id"]))
    flash(f"Order #{order_id} delivered.", "success")
    return redirect(url_for("deliveries"))



# Administrator


@app.route("/admin/users")
@login_required("admin")
def admin_users():
    role = request.args.get("role", "")
    if role in ("member", "producer", "transporter"):
        users = query("SELECT * FROM users WHERE role = ? ORDER BY name", (role,))
    else:
        users = query("SELECT * FROM users WHERE role != 'admin' ORDER BY role, name")
    return render_template("admin_users.html", users=users, role=role)


@app.route("/admin/users/<int:user_id>/toggle-block", methods=["POST"])
@login_required("admin")
def toggle_block(user_id):
    target = query("SELECT * FROM users WHERE id = ? AND role != 'admin'", (user_id,), one=True)
    if target is None:
        abort(404)
    blocked = 0 if target["blocked"] else 1
    execute("UPDATE users SET blocked = ? WHERE id = ?", (blocked, user_id))
    label = target["farm_name"] or target["name"]
    flash(f"{label} is now {'blocked' if blocked else 'unblocked'}.", "success")
    return redirect(request.referrer or url_for("admin_users"))



# Error pages


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400,
                           message="The form expired. Please go back, refresh and try again."), 400


@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message="You don't have permission to see this page."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="We couldn't find this page."), 404


if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        init_db()
    app.run(debug=True)
