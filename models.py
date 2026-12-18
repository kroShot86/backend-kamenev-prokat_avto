from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import generate_password_hash, check_password_hash

db = SQLAlchemy()


class Car(db.Model):
    __tablename__ = 'cars'

    id = db.Column(db.Integer, primary_key=True)
    brand = db.Column(db.String(100), nullable=False, index=True)
    model = db.Column(db.String(100), nullable=False)
    price_per_day = db.Column(db.Integer, nullable=False)
    available = db.Column(db.Boolean, default=True, nullable=False)

    rentals = db.relationship('Rental', backref='car', lazy=True, cascade='all, delete-orphan')

    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "brand": self.brand,
            "model": self.model,
            "price_per_day": self.price_per_day,
            "available": self.available,
            "owner_id": self.owner_id
        }


class Rental(db.Model):
    __tablename__ = 'rentals'

    id = db.Column(db.Integer, primary_key=True)
    car_id = db.Column(db.Integer, db.ForeignKey('cars.id'), nullable=False)
    renter_name = db.Column(db.String(200), nullable=False)
    taken_at = db.Column(db.String(10), nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "car_id": self.car_id,
            "renter_name": self.renter_name,
            "taken_at": self.taken_at,
        }


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), default='user', nullable=False)
    email = db.Column(db.String(120), nullable=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password).decode('utf-8')


    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "role": self.role,
            "email": self.email
        }