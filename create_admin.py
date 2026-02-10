from app import app, db, User

def create_superuser():
    with app.app_context():
        # Controlliamo se esiste già un utente admin
        existing_admin = User.query.filter_by(username='admin').first()
        
        if not existing_admin:
            # Creiamo il Super Admin con tutti i permessi al massimo
            admin = User(
                username='admin',
                password='password123', # Cambiala pure qui se vuoi
                is_admin=True,
                has_calendar=True,
                is_public=True,
                can_view_others=True,
                can_write_others=True,
                master_edit=True
            )
            db.session.add(admin)
            db.session.commit()
            print("Utente Super Admin creato con successo!")
            print("Username: admin")
            print("Password: password123")
        else:
            print("L'utente admin esiste già.")

if __name__ == '__main__':
    create_superuser()