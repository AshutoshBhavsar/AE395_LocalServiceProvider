import os
import datetime
from flask import Flask, request, jsonify, render_template, send_from_directory, redirect, url_for
import math
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, get_jwt_identity
)
from flask_socketio import SocketIO, emit, join_room, leave_room
from werkzeug.security import generate_password_hash, check_password_hash
from flask_cors import CORS

# -------------------------
# Config
# -------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get("SERVISTO_DB") or f"sqlite:///{os.path.join(BASE_DIR, 'servisto.db')}"

app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)

app.config['SQLALCHEMY_DATABASE_URI'] = DB_PATH
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.environ.get("JWT_SECRET", "super-secret-servisto")
app.config['PROPAGATE_EXCEPTIONS'] = True

db = SQLAlchemy(app)
migrate = Migrate(app, db)
jwt = JWTManager(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

# -------------------------
# Models
# -------------------------
class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(140), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_provider = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    provider_profile = db.relationship("ProviderProfile", uselist=False, back_populates="user")
    reviews = db.relationship("Review", back_populates="author")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "is_provider": self.is_provider,
            "created_at": self.created_at.isoformat()
        }


class ProviderProfile(db.Model):
    __tablename__ = "provider_profiles"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True)
    bio = db.Column(db.Text)
    location = db.Column(db.String(200))
    rating_avg = db.Column(db.Float, default=0.0)
    rating_count = db.Column(db.Integer, default=0)

    user = db.relationship("User", back_populates="provider_profile")
    services = db.relationship("Service", back_populates="provider")
    bookings = db.relationship("Booking", back_populates="provider_profile")

    def to_dict(self):
        return {
            "id": self.id,
            "user": self.user.to_dict(),
            "bio": self.bio,
            "location": self.location,
            "rating_avg": self.rating_avg,
            "rating_count": self.rating_count
        }


class Service(db.Model):
    __tablename__ = "services"
    id = db.Column(db.Integer, primary_key=True)
    provider_id = db.Column(db.Integer, db.ForeignKey("provider_profiles.id"))
    title = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text)
    base_price = db.Column(db.Float, default=0.0)
    duration_minutes = db.Column(db.Integer, default=60)

    provider = db.relationship("ProviderProfile", back_populates="services")

    def to_dict(self):
        return {
            "id": self.id,
            "provider_id": self.provider_id,
            "title": self.title,
            "description": self.description,
            "base_price": self.base_price,
            "duration_minutes": self.duration_minutes
        }


class Booking(db.Model):
    __tablename__ = "bookings"
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    provider_profile_id = db.Column(db.Integer, db.ForeignKey("provider_profiles.id"))
    service_id = db.Column(db.Integer, db.ForeignKey("services.id"), nullable=True)
    scheduled_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(40), default="requested")
    price = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    notes = db.Column(db.Text, nullable=True)

    customer = db.relationship("User", foreign_keys=[customer_id])
    provider_profile = db.relationship("ProviderProfile", back_populates="bookings")
    service = db.relationship("Service")

    def to_dict(self):
        return {
            "id": self.id,
            "customer": self.customer.to_dict(),
            "provider_profile": self.provider_profile.to_dict(),
            "service": self.service.to_dict() if self.service else None,
            "scheduled_time": self.scheduled_time.isoformat(),
            "status": self.status,
            "price": self.price,
            "notes": self.notes,
            "created_at": self.created_at.isoformat()
        }


class Review(db.Model):
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    provider_profile_id = db.Column(db.Integer, db.ForeignKey("provider_profiles.id"))
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    author = db.relationship("User", back_populates="reviews")
    provider_profile = db.relationship("ProviderProfile")

    def to_dict(self):
        return {
            "id": self.id,
            "author": self.author.to_dict(),
            "provider_profile_id": self.provider_profile_id,
            "rating": self.rating,
            "comment": self.comment,
            "created_at": self.created_at.isoformat()
        }

# -------------------------
# Helper
# -------------------------
def recalc_provider_rating(profile):
    reviews = Review.query.filter_by(provider_profile_id=profile.id).all()
    if not reviews:
        profile.rating_avg = 0.0
        profile.rating_count = 0
    else:
        profile.rating_count = len(reviews)
        profile.rating_avg = sum(r.rating for r in reviews) / len(reviews)
    db.session.commit()


def provider_score(profile: ProviderProfile) -> float:
    """Ranking score using Bayesian rating + popularity.
    - prior mean C=4.0, weight m=10
    - score = 0.8*bayesian + 0.2*log10(1+rating_count)
    """
    v = profile.rating_count or 0
    R = profile.rating_avg or 0.0
    m = 10
    C = 4.0
    bayes = (v / (v + m)) * R + (m / (v + m)) * C if (v + m) > 0 else C
    pop = math.log10(1 + max(v, 0))
    return 0.8 * bayes + 0.2 * pop


def service_to_dict(svc: 'Service'):
    prof = svc.provider
    user = prof.user if prof else None
    return {
        "id": svc.id,
        "title": svc.title,
        "description": svc.description,
        "base_price": svc.base_price,
        "duration_minutes": svc.duration_minutes,
        "provider": {
            "id": prof.id if prof else None,
            "name": user.name if user else None,
            "location": prof.location if prof else None,
            "rating_avg": (prof.rating_avg if prof else 0.0),
            "rating_count": (prof.rating_count if prof else 0),
        },
    }

# -------------------------
# Auth Routes
# -------------------------
@app.route("/auth/register", methods=["POST"])
def register():
    data = request.json or request.form
    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    is_provider = data.get("is_provider", False)
    if not name or not email or not password:
        return jsonify({"msg": "name, email, password required"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"msg": "email already registered"}), 400
    user = User(name=name, email=email, is_provider=is_provider)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    if is_provider:
        db.session.add(ProviderProfile(user_id=user.id, bio=data.get("bio", ""), location=data.get("location", "")))
        db.session.commit()
    token = create_access_token(identity=user.id)
    return jsonify({"access_token": token, "user": user.to_dict()}), 201


@app.route("/auth/login", methods=["POST"])
def login():
    data = request.json or request.form
    email = data.get("email")
    password = data.get("password")
    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({"msg": "Invalid credentials"}), 401
    token = create_access_token(identity=user.id)
    return jsonify({"access_token": token, "user": user.to_dict()}), 200

# -------------------------
# Frontend Routes
# -------------------------
@app.route("/")
def index_page():
    return render_template("index.html")

@app.route("/login")
def login_page():
    return render_template("login.html")

@app.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html")

@app.route("/static/<path:path>")
def send_static_file(path):
    return send_from_directory("static", path)


@app.route("/services")
def services_page():
    return render_template("services.html")


# -------------------------
# Data APIs
# -------------------------
@app.get("/providers")
def providers_list():
    """Search provider profiles by user name, bio, or location.
    Used by the landing page search.
    """
    q = (request.args.get("q") or "").strip().lower()
    query = ProviderProfile.query.join(User)
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                User.name.ilike(like),
                ProviderProfile.bio.ilike(like),
                ProviderProfile.location.ilike(like),
            )
        )
    providers = query.order_by(ProviderProfile.rating_avg.desc()).limit(50).all()
    return jsonify([p.to_dict() for p in providers])


@app.get("/api/services")
def api_services():
    """List services with provider rating info, with search/sort/pagination."""
    q = (request.args.get("q") or "").strip()
    sort = (request.args.get("sort") or "rating_desc").lower()
    page = max(int(request.args.get("page", 1)), 1)
    page_size = min(max(int(request.args.get("page_size", 12)), 1), 50)

    query = Service.query.join(ProviderProfile)
    if q:
        like = f"%{q}%"
        query = query.filter(
            db.or_(
                Service.title.ilike(like),
                Service.description.ilike(like),
                ProviderProfile.location.ilike(like),
            )
        )

    # Sorting
    if sort == "price_asc":
        query = query.order_by(Service.base_price.asc())
    elif sort == "price_desc":
        query = query.order_by(Service.base_price.desc())
    elif sort == "popular":
        query = query.order_by(ProviderProfile.rating_count.desc(), ProviderProfile.rating_avg.desc())
    elif sort == "newest":
        query = query.order_by(Service.id.desc())
    else:  # rating_desc
        query = query.order_by(ProviderProfile.rating_avg.desc(), ProviderProfile.rating_count.desc())

    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return jsonify({
        "items": [service_to_dict(s) for s in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@app.get("/api/services/recommended")
def api_services_recommended():
    limit = min(max(int(request.args.get("limit", 12)), 1), 50)
    services = Service.query.join(ProviderProfile).all()
    scored = [
        (service_to_dict(s), provider_score(s.provider))
        for s in services
        if s.provider is not None
    ]
    scored.sort(key=lambda t: t[1], reverse=True)
    items = []
    for data, score in scored[:limit]:
        data["score"] = round(score, 4)
        items.append(data)
    return jsonify({"items": items, "total": len(scored)})


@app.get("/api/service/<int:service_id>")
def api_service_detail(service_id: int):
    svc = Service.query.get_or_404(service_id)
    return jsonify(service_to_dict(svc))


# -------------------------
# Dev utilities (optional seeding)
# -------------------------
@app.post("/dev/seed")
def dev_seed():
    if not app.debug:
        return jsonify({"msg": "seeding allowed only in debug"}), 403
    # If no users, seed users and providers
    created_users = 0
    created_services = 0
    if User.query.count() == 0:
        created_users = 4

    # Create customers and providers
    providers = [
        {"name": "Aarav Kumar", "email": "aarav@demo.io", "bio": "Expert electrician", "location": "Bengaluru", "rating": (4.7, 53)},
        {"name": "Neha Singh", "email": "neha@demo.io", "bio": "Home deep cleaning", "location": "Delhi", "rating": (4.9, 112)},
        {"name": "Rahul Verma", "email": "rahul@demo.io", "bio": "Plumbing specialist", "location": "Mumbai", "rating": (4.5, 34)},
        {"name": "Simran Kaur", "email": "simran@demo.io", "bio": "Beauty & salon", "location": "Chandigarh", "rating": (4.8, 88)},
    ]

    services_seed = [
        ("AC Repair & Service", "Fast AC repair and annual service", 799, 90, 0),
        ("Home Deep Cleaning", "Full home deep clean", 2499, 240, 1),
        ("Leak Fix & Plumbing", "Fix taps, leaks, bathroom fittings", 499, 60, 2),
        ("Salon at Home", "Premium salon services at home", 999, 120, 3),
        ("Electrical Wiring", "New wiring & safety checks", 1499, 180, 0),
    ]

    if created_users:
        for p in providers:
            user = User(name=p["name"], email=p["email"], is_provider=True)
            user.set_password("password")
            db.session.add(user)
            db.session.flush()
            prof = ProviderProfile(user_id=user.id, bio=p["bio"], location=p["location"],
                                   rating_avg=p["rating"][0], rating_count=p["rating"][1])
            db.session.add(prof)
            db.session.flush()
        db.session.commit()

    # Seed services if none exist
    if Service.query.count() == 0:
        profiles = ProviderProfile.query.all()
        for title, desc, price, dur, idx in services_seed:
            prof = profiles[idx % len(profiles)] if profiles else None
            if prof is None:
                continue
            svc = Service(provider_id=prof.id, title=title, description=desc, base_price=float(price), duration_minutes=dur)
            db.session.add(svc)
            created_services += 1
        db.session.commit()

    return jsonify({"msg": "seeded", "providers": ProviderProfile.query.count(), "services": Service.query.count(), "created_users": created_users, "created_services": created_services})

# -------------------------
# DB Init and Run
# -------------------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()

    # Allow configuring debug/reloader/port via environment for smoother local runs
    debug = os.environ.get("DEBUG", "1") == "1"
    use_reloader = os.environ.get("USE_RELOADER", "0") == "1" if debug else False
    port = int(os.environ.get("PORT", 5000))

    print(f"✅ Servisto backend ready on http://127.0.0.1:{port}")
    socketio.run(app, host="0.0.0.0", port=port, debug=debug, use_reloader=use_reloader)
