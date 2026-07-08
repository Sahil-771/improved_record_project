import os
from flask import Flask, request, render_template, redirect, url_for, flash,session
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from flask import send_file
from openpyxl import Workbook
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from io import BytesIO
from flask_wtf.csrf import CSRFProtect
from flask import send_file
from io import BytesIO
from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    login_required,
    logout_user,
    current_user,
    logout_user, 
    login_required
)
from flask import abort
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

database_url = os.getenv("DATABASE_URL")

# Railway compatibility (some environments use postgres://)
if database_url:
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = (
    database_url or "sqlite:///app.db"
)
print("Database:", app.config["SQLALCHEMY_DATABASE_URI"])
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SECURE"] = False #true when deployed on https
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

csrf = CSRFProtect(app)

class User(UserMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )
    role = db.Column(db.String(20), nullable=False, default="employee")
with app.app_context():
    db.create_all()



@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class MilkRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer = db.Column(db.Integer, unique=False, nullable=False)
    ammount = db.Column(db.Integer, unique=False, nullable=False)
    date = db.Column(db.String(12), nullable=False)

with app.app_context():
    db.create_all()


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username")
        password = request.form.get("password")

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password, password):

            login_user(user)

            return redirect(url_for("home"))

        flash("Invalid username or password")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():

    logout_user()

    return redirect(url_for("login"))


@app.route('/create-admin')
def create_admin():

    user = User.query.filter_by(username="admin").first()

    if user:
        return "Admin already exists."

    admin = User(
        username="admin",
        password=generate_password_hash("admin123"),
        role="admin"
    )

    db.session.add(admin)
    db.session.commit()

    return "Admin created successfully."


@app.route("/users")
@login_required
def users():

    if current_user.role != "admin":
        abort(403)

    all_users = User.query.all()

    return render_template(
        "users.html",
        users=all_users
    )


@app.route("/delete-user/<int:id>", methods=["POST"])
@login_required
def delete_user(id):

    if current_user.role != "admin":
        abort(403)

    user = User.query.get_or_404(id)

    # Prevent deleting admin
    if user.role == "admin":
        return "Admin cannot be deleted."

    db.session.delete(user)
    db.session.commit()

    return redirect(url_for("users"))



@app.route("/add-users", methods=["GET", "POST"])
@login_required
def add_users():

    if current_user.role != "admin":
        abort(403)

    if request.method == "POST":

        username = request.form.get("username")
        password = request.form.get("password")

        # Check if username already exists
        existing = User.query.filter_by(username=username).first()

        if existing:
            return "Username already exists"

        user = User(
            username=username,
            password=generate_password_hash(password),
            role="employee"      # <-- Write it here
        )

        db.session.add(user)
        db.session.commit()

        return redirect(url_for("users"))

    return render_template("add_users.html")


@app.route("/edit_user/<int:id>", methods=["GET", "POST"])
@login_required
def edit_user(id):

    if current_user.role != "admin":
        abort(403)

    user = User.query.get_or_404(id)

    if request.method == "POST":

        username = request.form.get("username").strip()
        password = request.form.get("password")

        existing = User.query.filter(
            User.username == username,
            User.id != id
        ).first()

        if existing:
            flash("Username already exists.", "danger")
            return redirect(url_for("edit_user", id=id))

        user.username = username

        # Update password only if one was entered
        if password:
            user.password = generate_password_hash(password)

        db.session.commit()

        flash("User updated successfully.", "success")

        return redirect(url_for("users"))

    return render_template("edit_user.html", user=user)



@app.route('/', methods=['GET', 'POST'])
@login_required
def home():
    if (request.method=='POST'):
        customer_id = request.form.get('customer_id')
        ammount = request.form.get('ammount')
        current_date = datetime.now().strftime("%Y-%m-%d")
        ammount = int(ammount)
        if ammount < 0:
            flash("Amount can not be negative", "danger")
            return redirect(url_for('home'))

        entry = MilkRecord(customer=customer_id, ammount=ammount, date = current_date)
        db.session.add(entry)
        db.session.commit()

        return redirect(url_for('home'))
    
    records = MilkRecord.query.order_by(MilkRecord.id.desc()).all()
    return render_template('index.html', records=records)

@app.route('/delete/<int:id>', methods=['POST'])
@login_required
def delete(id):

    record = MilkRecord.query.get_or_404(id)

    db.session.delete(record)
    db.session.commit()

    return redirect(url_for('home'))

@app.route('/filter', methods = ['GET', 'POST'])
@login_required
def filter():

    records = []
    total_amount = 0

    customer_id = ""
    start_date = ""
    end_date = ""
    show_customer = False

    if request.method == 'POST':
        customer_id = request.form.get('customer_id').strip()
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')

        show_customer = customer_id.lower() == "all"
        show_customer = True

        if show_customer:
            records = MilkRecord.query.filter(
                MilkRecord.date >= start_date,
                MilkRecord.date <= end_date
            ).all()

        else:

            records = MilkRecord.query.filter(
                MilkRecord.customer == int(customer_id),
                MilkRecord.date >= start_date,
                MilkRecord.date <= end_date
            ).all()

        total_amount = sum(record.ammount for record in records)

    return render_template(
        'filter.html',
        records=records,
        total_amount=total_amount,
        customer_id=customer_id,
        start_date=start_date,
        end_date=end_date,
        show_customer = show_customer
    )

@app.route('/export', methods=['POST'])
@login_required
def export():

    customer_id = request.form.get('customer_id')
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')

    if customer_id.lower() == "all":

        records = MilkRecord.query.filter(
            MilkRecord.date >= start_date,
            MilkRecord.date <= end_date
        ).all()

    else:

        records = MilkRecord.query.filter(
            MilkRecord.customer == int(customer_id),
            MilkRecord.date >= start_date,
            MilkRecord.date <= end_date
        ).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Milk Records"

    ws.append(["S.No.", "Customer_ID", "Date", "Amount"])

    total = 0

    for r in records:
        ws.append([
            r.id,
            r.customer,
            r.date,
            r.ammount
        ])
        total += r.ammount

    ws.append([])
    ws.append(["", "", "Total", total])

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    return send_file(
        output,
        download_name="Milk_Records.xlsx",
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.route('/export-pdf', methods=['POST'])
@login_required
def export_pdf():

    customer_id = request.form.get('customer_id')
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')

    if customer_id.lower() == "all":

        records = MilkRecord.query.filter(
            MilkRecord.date >= start_date,
            MilkRecord.date <= end_date
        ).all()

    else:

        records = MilkRecord.query.filter(
            MilkRecord.customer == int(customer_id),
            MilkRecord.date >= start_date,
            MilkRecord.date <= end_date
        ).all()

    buffer = BytesIO()

    doc = SimpleDocTemplate(buffer, pagesize=A4)

    data = [["S.No.", "Customer_ID", "Date", "Amount"]]

    total = 0

    for r in records:

        data.append([
            r.id,
            r.customer,
            r.date,
            r.ammount
        ])

        total += r.ammount

    data.append(["", "", "Total", total])

    table = Table(data)

    table.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 1, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('ALIGN',(0,0),(-1,-1),'CENTER'),
        ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
    ]))

    doc.build([table])

    buffer.seek(0)

    return send_file(
        buffer,
        download_name="Milk_Records.pdf",
        as_attachment=True,
        mimetype="application/pdf"
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
