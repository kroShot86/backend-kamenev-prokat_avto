from app import app
from models import db, User

def seed():
    with app.app_context():
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin', role='admin', email='admin@example.com')
            admin.set_password('admin-test-pass')
            db.session.add(admin)
            db.session.commit()
            print("Admin created")
        else:
            print("Admin already exists")

if __name__ == '__main__':
    seed()