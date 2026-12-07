from datetime import datetime, date
from functools import wraps
from flask import Flask, jsonify, redirect, render_template, request, session
from models import db, RoomType, Room, Availability, Guest, Booking, User, BOOKING_STATUSES
from sqlalchemy.exc import IntegrityError


def handle_value_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as e:
            return jsonify(error=str(e)), 400
    return wrapper

def parse_int(val, field):
    if val is None or isinstance(val, bool):
        raise ValueError(f"{field} is required and must be an integer")
    try:
        return int(val)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an integer")

def parse_float(val, field):
    if val is None or isinstance(val, bool):
        raise ValueError(f"{field} is required and must be a number")
    try:
        return float(val)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a number")

def parse_date(val, field):
    if not val or not isinstance(val, str):
        raise ValueError(f"{field} is required in YYYY-MM-DD format")
    try:
        return datetime.strptime(val, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"{field} must be in YYYY-MM-DD format")

def find_conflict(room_id, start, end, exclude_id=None):
    q = Availability.query.filter(
        Availability.room_id == room_id,
        Availability.start_date <= end,
        Availability.end_date >= start,
    )
    if exclude_id:
        q = q.filter(Availability.id != exclude_id)
    return q.first()

def payload():
    return request.get_json(silent=True) or {}

def err(message, status=400):
    return jsonify(error=message), status

def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None

def require_login():
    # Allow login/logout/static and the root page
    if request.path in ("/", "/api/auth/login", "/api/auth/logout"):
        return
    if request.path.startswith("/static/"):
        return
    if request.path.startswith("/api/"):
        if not current_user():
            return jsonify(error="Login required"), 401
        
def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user():
            return jsonify(error="Login required"), 401
        return view(*args, **kwargs)
    return wrapper

def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                return jsonify(error="Login required"), 401
            if user.role not in roles:
                return jsonify(error="Insufficient permissions"), 403
            return view(*args, **kwargs)
        return wrapper
    return decorator

def create_app():
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///hotel.db"
    app.secret_key = "dev-secret-change-in-production"

    db.init_app(app)

    def _seed_demo_data():
        if RoomType.query.first():
            return
        std = RoomType(name="Standard", description="Cozy single/double room", base_price=100.0, capacity=2)
        dlx = RoomType(name="Deluxe", description="Spacious room with city view", base_price=180.0, capacity=3)
        db.session.add_all([std, dlx])
        db.session.commit()

        r1 = Room(room_number="101", floor=1, status="available", room_type_id=std.id)
        r2 = Room(room_number="102", floor=1, status="available", room_type_id=std.id)
        r3 = Room(room_number="201", floor=2, status="available", room_type_id=dlx.id)
        db.session.add_all([r1, r2, r3])
        db.session.commit()

        a1 = Availability(room_id=r1.id, start_date=date(2026, 12, 10), end_date=date(2026, 12, 15), status="booked")
        db.session.add(a1)
        db.session.commit()
    def _seed_admin():
        if User.query.count() == 0:
            admin = User(username="admin", full_name="Administrator", role="manager")
            admin.set_password("admin123")
            db.session.add(admin)

            desk = User(username="desk", full_name="Front Desk", role="front_desk")
            desk.set_password("desk123")
            db.session.add(desk)
            db.session.commit()

    with app.app_context():
        db.create_all()
        _seed_demo_data()
        _seed_admin()
        with app.app_context():
         db.create_all()
        _seed_demo_data()
        _seed_admin()
  
    @app.before_request
    def _require_login():
        public_paths = ("/", "/api/auth/login", "/api/auth/logout", "/api/auth/me")
        if request.path in public_paths:
            return
        if request.path.startswith("/static/") or request.path.startswith("/invoice/"):
            return
        if not current_user():
            return jsonify(error="Login required"), 401


    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/room-types")
    def list_room_types():
        return jsonify([
            {
                "id": t.id,
                "name": t.name,
                "description": t.description,
                "base_price": t.base_price,
                "capacity": t.capacity,
            }
            for t in RoomType.query.all()
        ])

    @app.post("/api/room-types")
    @role_required("manager")
    @handle_value_errors
    def create_room_type():

        data = request.get_json() or {}
        name = (data.get("name") or "").strip()
        if not name:
            raise ValueError("name is required")
        rt = RoomType(
            name=name,
            description=data.get("description", ""),
            base_price=parse_float(data.get("base_price", 0), "base_price"),
            capacity=parse_int(data.get("capacity", 1), "capacity"),
        )
        db.session.add(rt)
        db.session.commit()
        return jsonify({"id": rt.id, "name": rt.name}), 201

    @app.put("/api/room-types/<int:type_id>")
    @role_required("manager")
    @handle_value_errors
    def update_room_type(type_id):
        rt = db.session.get(RoomType, type_id)
        if not rt:
            return jsonify(error="Room type not found"), 404
        data = request.get_json() or {}
        if "name" in data:
            name = (data["name"] or "").strip()
            if not name:
                raise ValueError("name cannot be empty")
            rt.name = name
        if "description" in data:
            rt.description = data["description"]
        if "base_price" in data:
            rt.base_price = parse_float(data["base_price"], "base_price")
        if "capacity" in data:
            rt.capacity = parse_int(data["capacity"], "capacity")
        db.session.commit()
        return jsonify({"id": rt.id, "name": rt.name})

    @app.delete("/api/room-types/<int:type_id>")
    @role_required("manager")
    def delete_room_type(type_id):
        rt = db.session.get(RoomType, type_id)
        if not rt:
            return jsonify(error="Room type not found"), 404
        if Room.query.filter_by(room_type_id=type_id).first():
            return jsonify(error="Cannot delete room type in use by existing rooms"), 409
        db.session.delete(rt)
        db.session.commit()
        return jsonify({"deleted": type_id})


    # --- ROOMS ---
    @app.get("/api/rooms")
    def list_rooms():
        return jsonify([
            {
                "id": r.id,
                "room_number": r.room_number,
                "floor": r.floor,
                "room_type_id": r.room_type_id,
                "status": r.status,
            }
            for r in Room.query.all()
        ])

    @app.post("/api/rooms")
    @handle_value_errors
    def create_room():
        data = request.get_json() or {}
        room_number = (data.get("room_number") or "").strip()
        if not room_number:
            raise ValueError("room_number is required")
        room_type_id = parse_int(data.get("room_type_id"), "room_type_id")
        if not db.session.get(RoomType, room_type_id):
            raise ValueError("room_type_id not found")
        room = Room(
            room_number=room_number,
            floor=parse_int(data.get("floor", 1), "floor"),
            status=data.get("status", "available"),
            room_type_id=room_type_id,
        )
        db.session.add(room)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify(error=f"Room {room_number} already exists"), 409
        return jsonify({"id": room.id, "room_number": room.room_number}), 201

    @app.get("/api/rooms/<int:room_id>")
    def get_room(room_id):
        room = db.session.get(Room, room_id)
        if not room:
            return jsonify(error="Room not found"), 404
        return jsonify({
            "id": room.id,
            "room_number": room.room_number,
            "floor": room.floor,
            "room_type_id": room.room_type_id,
            "status": room.status,
        })

    @app.put("/api/rooms/<int:room_id>")
    @handle_value_errors
    def update_room(room_id):
        room = db.session.get(Room, room_id)
        if not room:
            return jsonify(error="Room not found"), 404
        data = request.get_json() or {}
        if "room_number" in data:
            rn = (data["room_number"] or "").strip()
            if not rn:
                raise ValueError("room_number cannot be empty")
            room.room_number = rn
        if "floor" in data:
            room.floor = parse_int(data["floor"], "floor")
        if "status" in data:
            room.status = data["status"]
        if "room_type_id" in data:
            rt_id = parse_int(data["room_type_id"], "room_type_id")
            if not db.session.get(RoomType, rt_id):
                raise ValueError("room_type_id not found")
            room.room_type_id = rt_id
        db.session.commit()
        return jsonify({"id": room.id, "room_number": room.room_number, "status": room.status})

    @app.delete("/api/rooms/<int:room_id>")
    def delete_room(room_id):
        room = db.session.get(Room, room_id)
        if not room:
            return jsonify(error="Room not found"), 404
        db.session.delete(room)
        db.session.commit()
        return jsonify({"deleted": room_id})

    # --- AVAILABILITY ---
    @app.get("/api/availability")
    def list_availability():
        return jsonify([
            {
                "id": a.id,
                "room_id": a.room_id,
                "start_date": a.start_date.isoformat(),
                "end_date": a.end_date.isoformat(),
                "status": a.status,
            }
            for a in Availability.query.all()
        ])

    @app.post("/api/availability")
    @handle_value_errors
    def create_availability():
        data = request.get_json() or {}
        room_id = parse_int(data.get("room_id"), "room_id")
        if not db.session.get(Room, room_id):
            raise ValueError("room_id not found")
        start = parse_date(data.get("start_date"), "start_date")
        end = parse_date(data.get("end_date"), "end_date")
        if start > end:
            raise ValueError("start_date after end_date")
        if find_conflict(room_id, start, end):
            return jsonify(error="Period overlaps existing record"), 409
        rec = Availability(
            room_id=room_id,
            start_date=start,
            end_date=end,
            status=data.get("status", "booked"),
        )
        db.session.add(rec)
        db.session.commit()
        return jsonify({"id": rec.id}), 201
        return jsonify({"id": rec.id}), 201

    @app.get("/api/guests")
    def list_guests():
        return jsonify([
            {
                "id": g.id,
                "first_name": g.first_name,
                "last_name": g.last_name,
                "email": g.email,
                "phone": g.phone,
                "id_number": g.id_number,
                "created_at": g.created_at.isoformat() if g.created_at else None,
            }
            for g in Guest.query.all()
        ])

    @app.post("/api/guests")
    @handle_value_errors
    def create_guest():
        data = request.get_json() or {}
        first_name = (data.get("first_name") or "").strip()
        last_name = (data.get("last_name") or "").strip()
        email = (data.get("email") or "").strip()
        if not first_name or not last_name or not email:
            raise ValueError("first_name, last_name, and email are required")
        if Guest.query.filter_by(email=email).first():
            return jsonify(error="Guest with this email already exists"), 409
        guest = Guest(
            first_name=first_name,
            last_name=last_name,
            email=email,
            phone=(data.get("phone") or "").strip(),
            id_number=(data.get("id_number") or "").strip(),
        )
        db.session.add(guest)
        db.session.commit()
        return jsonify({"id": guest.id, "first_name": guest.first_name, "last_name": guest.last_name}), 201

    @app.get("/api/guests/<int:guest_id>")
    def get_guest(guest_id):
        guest = db.session.get(Guest, guest_id)
        if not guest:
            return jsonify(error="Guest not found"), 404
        return jsonify({
            "id": guest.id,
            "first_name": guest.first_name,
            "last_name": guest.last_name,
            "email": guest.email,
            "phone": guest.phone,
            "id_number": guest.id_number,
            "created_at": guest.created_at.isoformat() if guest.created_at else None,
        })

    @app.put("/api/guests/<int:guest_id>")
    @handle_value_errors
    def update_guest(guest_id):

        guest = db.session.get(Guest, guest_id)
        if not guest:
            return jsonify(error="Guest not found"), 404
        data = request.get_json() or {}
        first_name = (data.get("first_name") or "").strip()
        last_name = (data.get("last_name") or "").strip()
        email = (data.get("email") or "").strip()
        phone = (data.get("phone") or "").strip()
        id_number = (data.get("id_number") or "").strip()
        if not first_name or not last_name or not email:
            raise ValueError("first_name, last_name, and email are required")
        if Guest.query.filter_by(email=email).first() and Guest.query.filter_by(email=email).first().id != guest_id:
            return jsonify(error="Guest with this email already exists"), 409
        guest.first_name = first_name
        guest.last_name = last_name
        guest.email = email
        guest.phone = phone
        guest.id_number = id_number
        db.session.commit()
        return jsonify({
            "id": guest.id,
            "first_name": guest.first_name,
            "last_name": guest.last_name,
            "email": guest.email,
            "phone": guest.phone,
            "id_number": guest.id_number,
            "created_at": guest.created_at.isoformat() if guest.created_at else None,
        })
    
    @app.post("/api/auth/login")
    def login():
        data = payload()
        username = (data.get("username") or "").strip()
        password = data.get("password") or ""
        user = User.query.filter_by(username=username).first()
        if not user or not user.check_password(password):
            return err("Invalid username or password", 401)
        session["user_id"] = user.id
        return jsonify(user.to_dict())

    @app.post("/api/auth/logout")
    def logout():
        session.pop("user_id", None)
        return "", 204
    
    @app.get("/api/auth/me")
    def me():
        user = current_user()
        if not user:
            return err("Not logged in", 401)
        return jsonify(user.to_dict())

  
    def _build_invoice(booking: Booking) -> dict:
        room = booking.room
        guest = booking.guest
        room_type = room.room_type if room else None
        nights = (booking.check_out - booking.check_in).days
        rate = room_type.base_price if room_type else 0.0
        subtotal = round(rate * nights, 2)
        tax_rate = 0.10
        tax = round(subtotal * tax_rate, 2)
        total = round(subtotal + tax, 2)

        def fmt(d):
            return d.strftime("%b %d, %Y")

        return {
            "invoice_number": f"INV-{booking.id:06d}",
            "issued_at_display": datetime.utcnow().strftime("%b %d, %Y"),
            "status": booking.status,
            "guest": guest.to_dict() if guest else {
                "full_name": "—", "email": "", "phone": ""
            },
            "room": {
                "room_number": room.room_number if room else "—",
                "room_type": room_type.name if room_type else "—",
                "floor": room.floor if room else "—",
            },
            "check_in_display": fmt(booking.check_in),
            "check_out_display": fmt(booking.check_out),
            "line_items": [{
                "description": f"{room_type.name if room_type else 'Room'} stay",
                "rate": rate,
                "nights": nights,
                "amount": subtotal,
            }],
            "subtotal": subtotal,
            "tax_rate": tax_rate,
            "tax": tax,
            "total": total,
        }


    @app.get("/invoice/<int:booking_id>")
    def invoice_page(booking_id: int):
        if not session.get("user_id"):
            return redirect("/")
        booking = db.session.get(Booking, booking_id)
        if booking is not None:
            return render_template("invoice.html", invoice=_build_invoice(booking))

        avail = db.session.get(Availability, booking_id)
        if avail is None:
            return "Invoice not found", 404

        room = db.session.get(Room, avail.room_id)
        room_type = db.session.get(RoomType, room.room_type_id) if room else None
        nights = max((avail.end_date - avail.start_date).days, 1)
        rate = float(room_type.base_price) if room_type else 0.0
        subtotal = round(rate * nights, 2)
        tax_rate = 0.10
        tax = round(subtotal * tax_rate, 2)
        total = round(subtotal + tax, 2)
        invoice = {
            "invoice_number": f"INV-{avail.id:06d}",
            "issued_at_display": datetime.utcnow().strftime("%b %d, %Y"),
            "status": avail.status,
            "guest": {"full_name": "Walk-in Guest", "email": "—", "phone": "—"},
            "room": {
                "room_number": room.room_number if room else "—",
                "room_type": room_type.name if room_type else "—",
                "floor": room.floor if room else "—",
            },
            "check_in_display": avail.start_date.strftime("%b %d, %Y"),
            "check_out_display": avail.end_date.strftime("%b %d, %Y"),
            "line_items": [{
                "description": f"{room_type.name if room_type else 'Room'} stay",
                "rate": rate,
                "nights": nights,
                "amount": subtotal,
            }],
            "subtotal": subtotal,
            "tax_rate": tax_rate,
            "tax": tax,
            "total": total,
        }
        return render_template("invoice.html", invoice=invoice)

    @app.get("/api/bookings/<int:booking_id>/invoice")
    def get_invoice(booking_id: int):
        booking = db.session.get(Booking, booking_id)
        if booking is None:
            return err("Booking not found", 404)
        return jsonify(_build_invoice(booking))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
