import os
import time
import requests
import redis
import json as _json
from datetime import timedelta
from functools import wraps
from flask import Flask, request, jsonify, g, render_template, session
from pydantic import BaseModel, Field, ValidationError
from dotenv import load_dotenv
from flask_migrate import Migrate
from flask_bcrypt import Bcrypt
from flask_jwt_extended import (
    JWTManager, create_access_token, verify_jwt_in_request, get_jwt_identity
)
from flask_wtf.csrf import CSRFProtect, generate_csrf, validate_csrf, CSRFError
from sqlalchemy import func

from models import db, Car, Rental, User

load_dotenv()

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///cars.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'super-secret-default-change-me')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(seconds=int(os.getenv('JWT_TTL_SECONDS', 3600)))
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'super-secret-key-change-me')
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = False
app.config['REPORTS_URL'] = os.getenv('REPORTS_URL', 'http://reports:5000')
app.config['REDIS_URL'] = os.getenv('REDIS_URL', 'redis://redis:6379/0')

db.init_app(app)
migrate = Migrate(app, db)
bcrypt = Bcrypt(app)
jwt = JWTManager(app)
csrf = CSRFProtect(app)


def _redis():
    return redis.Redis.from_url(app.config['REDIS_URL'])


def _cache_invalidate():
    try:
        _redis().delete('stats')
    except Exception as e:
        print(f"[backend] cache invalidate failed: {e}", flush=True)


# Модели Pydantic
class UserIn(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    email: str | None = None


class CarIn(BaseModel):
    brand: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    price_per_day: int = Field(..., ge=0)
    available: bool = True


class CarPatch(BaseModel):
    brand: str | None = Field(default=None, min_length=1)
    model: str | None = Field(default=None, min_length=1)
    price_per_day: int | None = Field(default=None, ge=0)
    available: bool | None = None


class RentalIn(BaseModel):
    renter_name: str = Field(..., min_length=1)
    taken_at: str = Field(..., min_length=10, max_length=10)


# Логирование
@app.before_request
def start_timer():
    g.start_time = time.time()


@app.after_request
def log_request(response):
    if hasattr(g, 'start_time'):
        duration = (time.time() - g.start_time) * 1000
        print(f"{request.method} {request.path} {response.status_code} {duration:.1f}ms", flush=True)
    return response


@app.before_request
def csrf_protect_for_cookies():
    if request.method in ['GET', 'HEAD', 'OPTIONS']:
        return

    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer ') or request.authorization:
        return

    if request.path in ['/auth/register', '/auth/login', '/auth/session', '/auth/logout']:
        return

    if session.get('user_id'):
        token = request.headers.get('X-CSRFToken') or request.form.get('csrf_token')
        if not token:
            return jsonify({"error": "CSRF token is missing"}), 403
        try:
            validate_csrf(token)
        except CSRFError:
            return jsonify({"error": "Invalid CSRF token"}), 403


# Хелпер валидации
def validate(model_cls, data):
    try:
        return model_cls(**data), None
    except ValidationError as e:
        err = e.errors()[0]
        field = err['loc'][0]
        return None, (jsonify({"error": err['msg'], "field": field}), 400)


# Health
@app.get('/health')
def health():
    return jsonify({"status": "ok"})


# Отдача страницы
@app.route('/')
def index():
    return render_template('index.html')


# Декораторы авторизации
def auth_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            try:
                verify_jwt_in_request()
                user_id = get_jwt_identity()
                user = db.session.get(User, int(user_id))
                if user:
                    g.current_user = user
                    return f(*args, **kwargs)
            except Exception:
                return jsonify({"error": "Invalid token"}), 401

        auth = request.authorization
        if auth and auth.username and auth.password:
            user = User.query.filter_by(username=auth.username).first()
            if user and user.check_password(auth.password):
                g.current_user = user
                return f(*args, **kwargs)

        user_id = session.get('user_id')
        if user_id:
            user = db.session.get(User, int(user_id))
            if user:
                g.current_user = user
                return f(*args, **kwargs)

        return jsonify({"error": "Unauthorized"}), 401

    return decorated


def owner_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = getattr(g, 'current_user', None)
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        car_id = kwargs.get('car_id')
        if car_id is None:
            return jsonify({"error": "Missing car_id"}), 400

        car = db.session.get(Car, car_id)
        if not car:
            return jsonify({"error": "not found"}), 404

        if user.role == 'admin':
            g.car = car
            return f(*args, **kwargs)

        if car.owner_id != user.id:
            return jsonify({"error": "Forbidden: You do not own this car"}), 403

        g.car = car
        return f(*args, **kwargs)

    return decorated


# Эндпоинты
@app.post('/auth/register')
@csrf.exempt
def register():
    body = request.get_json(silent=True)
    if body is None:
        return jsonify({"error": "Invalid JSON", "field": "body"}), 400

    user_in, err = validate(UserIn, body)
    if err:
        return err

    if User.query.filter_by(username=user_in.username).first():
        return jsonify({"error": "Username already exists"}), 409

    user = User(username=user_in.username, email=user_in.email)
    user.set_password(user_in.password)
    user.role = 'user'
    db.session.add(user)
    db.session.commit()
    return jsonify(user.to_dict()), 201


@app.post('/auth/login')
@csrf.exempt
def login():
    body = request.get_json(silent=True)
    if not body or 'username' not in body or 'password' not in body:
        return jsonify({"error": "Missing username or password"}), 400

    user = User.query.filter_by(username=body['username']).first()
    if not user or not user.check_password(body['password']):
        return jsonify({"error": "Invalid credentials"}), 401

    access_token = create_access_token(identity=str(user.id), additional_claims={"role": user.role})
    return jsonify({"access_token": access_token}), 200


@app.post('/auth/session')
@csrf.exempt
def login_session():
    body = request.get_json(silent=True)
    if not body or 'username' not in body or 'password' not in body:
        return jsonify({"error": "Missing username or password"}), 400

    user = User.query.filter_by(username=body['username']).first()
    if not user or not user.check_password(body['password']):
        return jsonify({"error": "Invalid credentials"}), 401

    session['user_id'] = user.id
    session['role'] = user.role

    response = jsonify({"message": "Logged in"})
    response.headers['X-CSRFToken'] = generate_csrf()
    return response, 200


@app.post('/auth/logout')
@csrf.exempt
def logout():
    session.clear()
    return jsonify({"message": "Logged out"}), 200


@app.get('/auth/me')
@auth_required
def me():
    user = g.current_user
    return jsonify(user.to_dict())


@app.post('/api/cars')
@auth_required
@csrf.exempt
def create_car():
    body = request.get_json(silent=True)
    if body is None:
        return jsonify({"error": "Invalid JSON", "field": "body"}), 400

    car_in, err = validate(CarIn, body)
    if err:
        return err

    user = g.current_user
    car = Car(**car_in.model_dump())
    car.owner_id = user.id
    db.session.add(car)
    db.session.commit()
    _cache_invalidate()
    return jsonify(car.to_dict()), 201


@app.get('/api/cars')
def list_cars():
    limit = request.args.get('limit', type=int)
    offset = request.args.get('offset', default=0, type=int)
    brand = request.args.get('brand')
    q = request.args.get('q')

    query = Car.query
    if brand is not None:
        query = query.filter(Car.brand == brand)
    if q:
        query = query.filter(Car.brand.ilike(f'%{q}%'))

    if limit is not None:
        query = query.offset(offset).limit(limit)
    else:
        query = query.offset(offset)

    cars = query.all()
    return jsonify([c.to_dict() for c in cars])


@app.get('/api/cars/<int:car_id>')
def get_car(car_id):
    car = db.session.get(Car, car_id)
    if not car:
        return jsonify({"error": "not found"}), 404
    return jsonify(car.to_dict())


@app.patch('/api/cars/<int:car_id>')
@auth_required
@owner_required
@csrf.exempt
def update_car(car_id):
    car = g.car
    body = request.get_json(silent=True)
    if body is None:
        return jsonify({"error": "Invalid JSON", "field": "body"}), 400

    patch, err = validate(CarPatch, body)
    if err:
        return err

    for key, value in patch.model_dump(exclude_unset=True).items():
        setattr(car, key, value)
    db.session.commit()
    _cache_invalidate()
    return jsonify(car.to_dict())


@app.delete('/api/cars/<int:car_id>')
@auth_required
@owner_required
@csrf.exempt
def delete_car(car_id):
    car = g.car
    db.session.delete(car)
    db.session.commit()
    _cache_invalidate()
    return '', 204


@app.post('/api/cars/<int:car_id>/rentals')
@auth_required
@csrf.exempt
def create_rental(car_id):
    car = db.session.get(Car, car_id)
    if not car:
        return jsonify({"error": "Car not found"}), 404

    if not car.available:
        return jsonify({"error": "Car is not available"}), 409

    body = request.get_json(silent=True)
    if body is None:
        return jsonify({"error": "Invalid JSON", "field": "body"}), 400

    rental_in, err = validate(RentalIn, body)
    if err:
        return err

    try:
        r = requests.post(
            f"{app.config['REPORTS_URL']}/report",
            json={
                "car_id": car_id,
                "renter_name": rental_in.renter_name,
                "taken_at": rental_in.taken_at,
            },
            timeout=3,
        )
        if r.status_code >= 500:
            return jsonify({"error": "Reports service error"}), 503
    except requests.RequestException:
        return jsonify({"error": "Reports service unavailable"}), 503

    rental = Rental(car_id=car_id, renter_name=rental_in.renter_name, taken_at=rental_in.taken_at)
    car.available = False
    db.session.add(rental)
    db.session.commit()

    try:
        _redis().xadd(
            "rentals",
            {"event": f"rental created renter={rental_in.renter_name}"},
            maxlen=1000,
        )
    except Exception as e:
        print(f"[backend] publish failed: {e}", flush=True)

    _cache_invalidate()
    return jsonify(rental.to_dict()), 201


@app.get('/api/cars/<int:car_id>/rentals')
def list_rentals(car_id):
    car = db.session.get(Car, car_id)
    if not car:
        return jsonify({"error": "Car not found"}), 404
    return jsonify([r.to_dict() for r in car.rentals])


@app.get('/api/cars/stats')
def stats():
    r = _redis()
    try:
        cached = r.get('stats')
    except Exception as e:
        print(f"[backend] cache read failed: {e}", flush=True)
        cached = None

    if cached:
        resp = jsonify(_json.loads(cached))
        resp.headers['X-Cache'] = 'HIT'
        return resp

    rows = (
        db.session.query(
            Car.brand,
            func.count(Rental.id).label('rentals_count'),
            func.sum(Car.price_per_day).label('total_price'),
            func.avg(Car.price_per_day).label('avg_price'),
        )
        .outerjoin(Rental, Rental.car_id == Car.id)
        .group_by(Car.brand)
        .all()
    )
    result = [
        {
            "brand": r.brand,
            "rentals_count": int(r.rentals_count or 0),
            "total_price": int(r.total_price or 0),
            "avg_price": float(r.avg_price or 0),
        }
        for r in rows
    ]
    try:
        r.set('stats', _json.dumps(result), ex=60)
    except Exception as e:
        print(f"[backend] cache write failed: {e}", flush=True)

    resp = jsonify(result)
    resp.headers['X-Cache'] = 'MISS'
    return resp


@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    return response


if __name__ == '__main__':
    app.run(port=8000, debug=True)