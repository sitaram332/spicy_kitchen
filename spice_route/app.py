"""Spice Route restaurant app.  Run: pip install flask && python app.py"""
import json, os, secrets, sqlite3
from datetime import date
from flask import Flask, abort, flash, g, redirect, render_template_string, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(16)
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")  # change before going live
DB = "restaurant.db"
STATUSES = ["Received", "Preparing", "Ready", "Completed", "Cancelled"]

# category: [(name, price in rupees, is_veg)]
MENU = {
    "Starters": [("Paneer Tikka", 240, 1), ("Gobi Manchurian", 180, 1), ("Chicken 65", 260, 0), ("Apollo Fish", 320, 0)],
    "Soups and salads": [("Tomato Soup", 120, 1), ("Sweet Corn Chicken Soup", 160, 0), ("Greek Salad", 190, 1)],
    "South Indian": [("Masala Dosa", 110, 1), ("Idli Sambar", 70, 1), ("Pesarattu", 100, 1), ("Gongura Chicken", 320, 0)],
    "North Indian": [("Butter Chicken", 340, 0), ("Palak Paneer", 250, 1), ("Dal Makhani", 220, 1), ("Mutton Rogan Josh", 420, 0)],
    "Biryani and rice": [("Veg Biryani", 220, 1), ("Chicken Dum Biryani", 280, 0), ("Mutton Biryani", 390, 0), ("Curd Rice", 120, 1)],
    "Breads": [("Butter Naan", 60, 1), ("Tandoori Roti", 35, 1), ("Garlic Naan", 75, 1)],
    "Chinese": [("Veg Hakka Noodles", 180, 1), ("Chicken Fried Rice", 220, 0), ("Chilli Chicken", 270, 0)],
    "Italian and fast food": [("Margherita Pizza", 260, 1), ("Chicken Pizza", 340, 0), ("Alfredo Pasta", 250, 1), ("Veg Burger", 150, 1)],
    "Desserts": [("Gulab Jamun", 90, 1), ("Double Ka Meetha", 110, 1), ("Kulfi", 80, 1), ("Brownie with Ice Cream", 180, 1)],
    "Drinks": [("Filter Coffee", 50, 1), ("Sweet Lassi", 90, 1), ("Fresh Lime Soda", 70, 1), ("Mango Milkshake", 130, 1)],
}

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()

def init_db():
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS dishes(id INTEGER PRIMARY KEY, category TEXT, name TEXT, price INTEGER, veg INTEGER, available INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, kind TEXT, address TEXT, items TEXT, total INTEGER, status TEXT DEFAULT 'Received');
    CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, day TEXT, time TEXT, guests INTEGER);
    """)
    if not con.execute("SELECT 1 FROM dishes").fetchone():
        con.executemany("INSERT INTO dishes(category,name,price,veg) VALUES(?,?,?,?)",
                        [(c, *d) for c, items in MENU.items() for d in items])
    con.commit()
    con.close()

BASE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Spice Route</title><style>
body{margin:0;font-family:Verdana,sans-serif;background:#f3f7f4;color:#14281f}
nav{background:#0f4c3a;padding:14px 5%;display:flex;gap:20px;flex-wrap:wrap}
nav a{color:#fff;text-decoration:none}nav b{color:#ffc53d;margin-right:auto;font:700 1.3rem Georgia}
main{max-width:900px;margin:auto;padding:20px}h1,h2{font-family:Georgia;color:#0f4c3a}
.row{display:flex;gap:10px;align-items:center;justify-content:space-between;padding:10px 0;border-bottom:1px solid #cbdcd2;flex-wrap:wrap}
input,select,button{font:inherit;padding:8px;border:1px solid #9ab5a6;border-radius:4px}
button{background:#ffc53d;border-color:#ffc53d;cursor:pointer}.stack{display:grid;gap:10px;max-width:420px}
.v{color:#15803d}.n{color:#b91c1c}.msg{background:#fff1c2;padding:10px}</style>
<nav><b>Spice Route</b><a href="/">Menu</a><a href="/cart">Cart ({{ session.get('cart',{}).values()|sum }})</a>
<a href="/book">Book a table</a><a href="/track">Track order</a><a href="/admin">Admin</a></nav>
<main>{% for m in get_flashed_messages() %}<p class=msg>{{ m }}</p>{% endfor %}BODY</main>"""

def page(body, **ctx):
    session.setdefault("csrf", secrets.token_hex(16))
    body = body.replace("CSRF", '<input type=hidden name=csrf value="{{ session.csrf }}">')
    return render_template_string(BASE.replace("BODY", body), **ctx)

@app.before_request
def check_csrf():
    if request.method == "POST" and request.form.get("csrf") != session.get("csrf"):
        abort(400)

@app.route("/")
def menu():
    q, cat, veg = (request.args.get(k, "") for k in ("q", "cat", "veg"))
    sql, args = "SELECT * FROM dishes WHERE available=1 AND name LIKE ?", [f"%{q}%"]
    if cat:
        sql += " AND category=?"; args.append(cat)
    if veg in ("0", "1"):
        sql += " AND veg=?"; args.append(int(veg))
    dishes = db().execute(sql + " ORDER BY id", args).fetchall()
    return page("""<h1>Our menu</h1><form>
<input name=q placeholder="Search dishes" value="{{ q }}">
<select name=cat><option value="">All categories</option>{% for c in cats %}<option {{ 'selected' if c==cat }}>{{ c }}</option>{% endfor %}</select>
<select name=veg><option value="">Veg and non-veg</option><option value=1 {{ 'selected' if veg=='1' }}>Veg</option><option value=0 {{ 'selected' if veg=='0' }}>Non-veg</option></select>
<button>Show</button></form>
{% for group, items in dishes|groupby('category') %}<h2>{{ group }}</h2>
{% for d in items %}<div class=row><span><span class="{{ 'v' if d.veg else 'n' }}">{{ '● Veg' if d.veg else '▲ Non-veg' }}</span> {{ d.name }}</span>
<form method=post action="/add/{{ d.id }}">CSRF ₹{{ d.price }} <button>Add to cart</button></form></div>{% endfor %}
{% else %}<p>No dishes match. Clear the search or choose another category.</p>{% endfor %}""",
                dishes=dishes, cats=MENU, q=q, cat=cat, veg=veg)

@app.post("/add/<int:dish_id>")
def add(dish_id):
    if not db().execute("SELECT 1 FROM dishes WHERE id=? AND available=1", (dish_id,)).fetchone():
        abort(404)
    cart = session.get("cart", {})
    cart[str(dish_id)] = min(cart.get(str(dish_id), 0) + 1, 20)
    session["cart"] = cart
    flash("Added to cart")
    return redirect(request.referrer or "/")

def cart_lines():
    lines = []
    for i, qty in session.get("cart", {}).items():
        d = db().execute("SELECT * FROM dishes WHERE id=? AND available=1", (i,)).fetchone()
        if d:
            lines.append({"id": i, "name": d["name"], "qty": qty, "amount": d["price"] * qty})
    return lines

@app.post("/remove/<i>")
def remove(i):
    cart = session.get("cart", {})
    cart.pop(i, None)
    session["cart"] = cart
    return redirect("/cart")

@app.route("/cart", methods=["GET", "POST"])
def cart():
    lines = cart_lines()
    sub = sum(x["amount"] for x in lines)
    tax = round(sub * 0.05)
    if request.method == "POST" and lines:
        f = request.form
        if f["kind"] == "Delivery" and not f["address"].strip():
            flash("Enter an address for delivery")
        else:
            cur = db().execute("INSERT INTO orders(name,phone,kind,address,items,total) VALUES(?,?,?,?,?,?)",
                (f["name"], f["phone"], f["kind"], f["address"], json.dumps([f"{x['name']} x {x['qty']}" for x in lines]), sub + tax))
            db().commit()
            session.pop("cart")
            flash(f"Order placed. Your order number is {cur.lastrowid}. Pay by cash or UPI on receipt.")
            return redirect("/track")
    return page("""<h1>Your cart</h1>{% for x in lines %}<div class=row><span>{{ x.name }} x {{ x.qty }}</span>
<form method=post action="/remove/{{ x.id }}">CSRF ₹{{ x.amount }} <button>Remove</button></form></div>{% endfor %}
{% if lines %}<p>Subtotal ₹{{ sub }}, tax (5%) ₹{{ tax }}, <b>total ₹{{ sub+tax }}</b></p>
<form method=post class=stack>CSRF<input name=name placeholder=Name required><input name=phone placeholder="10-digit phone" pattern="[0-9]{10}" required>
<select name=kind><option>Dine in</option><option>Takeaway</option><option>Delivery</option></select>
<input name=address placeholder="Address (delivery only)"><button>Place order</button></form>
{% else %}<p>Your cart is empty. <a href="/">Choose a dish</a>.</p>{% endif %}""", lines=lines, sub=sub, tax=tax)

@app.route("/track", methods=["GET", "POST"])
def track():
    order = None
    if request.method == "POST":
        order = db().execute("SELECT * FROM orders WHERE id=? AND phone=?", (request.form["id"], request.form["phone"])).fetchone()
        if not order:
            flash("No order found. Check the number and phone.")
    return page("""<h1>Track your order</h1><form method=post class=stack>CSRF
<input name=id type=number placeholder="Order number" required><input name=phone placeholder=Phone required><button>Check status</button></form>
{% if order %}<h2>Order {{ order.id }}: {{ order.status }}</h2><p>Total ₹{{ order.total }}</p>{% endif %}""", order=order)

@app.route("/book", methods=["GET", "POST"])
def book():
    if request.method == "POST":
        f = request.form
        taken = db().execute("SELECT COUNT(*) FROM bookings WHERE day=? AND time=?", (f["day"], f["time"])).fetchone()[0]
        if f["day"] < date.today().isoformat():
            flash("Choose today or a later date")
        elif taken >= 10:
            flash("That slot is full. Choose another time.")
        else:
            db().execute("INSERT INTO bookings(name,phone,day,time,guests) VALUES(?,?,?,?,?)",
                         (f["name"], f["phone"], f["day"], f["time"], f["guests"]))
            db().commit()
            flash("Table booked")
    return page("""<h1>Book a table</h1><form method=post class=stack>CSRF<input name=name placeholder=Name required>
<input name=phone placeholder="10-digit phone" pattern="[0-9]{10}" required><input name=day type=date min="{{ today }}" required>
<select name=time>{% for t in ['12:00','13:00','14:00','19:00','20:00','21:00'] %}<option>{{ t }}</option>{% endfor %}</select>
<input name=guests type=number min=1 max=12 value=2 required><button>Book table</button></form>""", today=date.today().isoformat())

@app.route("/admin", methods=["GET", "POST"])
def admin():
    f = request.form
    if request.method == "POST":
        if "password" in f:
            session["admin"] = secrets.compare_digest(f["password"].encode(), ADMIN_PASSWORD.encode())
        elif not session.get("admin"):
            abort(403)
        elif "status" in f and f["status"] in STATUSES:
            db().execute("UPDATE orders SET status=? WHERE id=?", (f["status"], f["order"]))
        elif "toggle" in f:
            db().execute("UPDATE dishes SET available=1-available WHERE id=?", (f["toggle"],))
        elif "dish" in f:
            db().execute("INSERT INTO dishes(category,name,price,veg) VALUES(?,?,?,?)",
                         (f["category"], f["dish"], int(f["price"]), int(f["veg"])))
        db().commit()
        return redirect("/admin")
    if not session.get("admin"):
        return page("<h1>Staff sign in</h1><form method=post>CSRF<input type=password name=password placeholder=Password> <button>Sign in</button></form>")
    q = lambda s: db().execute(s).fetchall()
    orders = [dict(o, items=", ".join(json.loads(o["items"]))) for o in q("SELECT * FROM orders ORDER BY id DESC")]
    return page("""<h1>Admin</h1><p>Sales (excluding cancelled): ₹{{ orders|rejectattr('status','eq','Cancelled')|sum(attribute='total') }}</p>
<h2>Orders</h2>{% for o in orders %}<div class=row><span>#{{ o.id }} {{ o.name }}, {{ o.phone }}, {{ o.kind }} {{ o.address }}<br>{{ o['items'] }} (₹{{ o.total }})</span>
<form method=post>CSRF<input type=hidden name=order value={{ o.id }}><select name=status>{% for s in statuses %}<option {{ 'selected' if s==o.status }}>{{ s }}</option>{% endfor %}</select> <button>Update</button></form></div>{% endfor %}
<h2>Bookings</h2>{% for b in bookings %}<p>{{ b.day }} {{ b.time }}: {{ b.name }}, {{ b.guests }} guests, {{ b.phone }}</p>{% endfor %}
<h2>Add a dish</h2><form method=post class=stack>CSRF<input name=dish placeholder="Dish name" required><input name=price type=number min=1 placeholder=Price required>
<select name=category>{% for c in cats %}<option>{{ c }}</option>{% endfor %}</select><select name=veg><option value=1>Veg</option><option value=0>Non-veg</option></select><button>Add dish</button></form>
<h2>Availability</h2>{% for d in dishes %}<form method=post class=row>CSRF<span>{{ d.name }}: {{ 'available' if d.available else 'sold out' }}</span><button name=toggle value={{ d.id }}>Change</button></form>{% endfor %}""",
        orders=orders, statuses=STATUSES, cats=MENU, bookings=q("SELECT * FROM bookings ORDER BY day,time"), dishes=q("SELECT * FROM dishes ORDER BY id"))

init_db()

if __name__ == "__main__":
    app.run()
