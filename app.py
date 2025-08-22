from flask import Flask, render_template, request, redirect, url_for, session, flash,jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime,timedelta
from flask_mail import Mail, Message
from werkzeug.utils import secure_filename
import os
import secrets
from functools import wraps
from sqlalchemy import func,desc
from sqlalchemy import or_, and_
import random
import time
import string
import openpyxl
import requests
from dateutil import parser


app = Flask(__name__)
app.secret_key = 'your_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:root@localhost/quiz'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Email Configuration
SMTP_USERNAME = 'mounikaannarapu560@gmail.com'
SMTP_PASSWORD = 'silm atku mply ehnq'  
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USERNAME'] = SMTP_USERNAME
app.config['MAIL_PASSWORD'] = SMTP_PASSWORD
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USE_SSL'] = False
app.config['MAIL_DEFAULT_SENDER'] = 'mounikaannarapu560@gmail.com'  

mail = Mail(app)

# ---------------------------- Models ----------------------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))
    phone = db.Column(db.String(20))
    address = db.Column(db.String(200))
    dob = db.Column(db.Date, nullable=False)  
    gender = db.Column(db.String(10), nullable=False)  
    role = db.Column(db.String(20), nullable=False, default='user')
    reset_token = db.Column(db.String(100), nullable=True)
    reset_token_expiry = db.Column(db.DateTime, nullable=True)

class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255))
    description = db.Column(db.Text)
    creator_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    is_published = db.Column(db.Boolean, default=False)
    allow_retake = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow) 
    deleted = db.Column(db.Boolean, default=False)
    creator = db.relationship('User', backref='quizzes')

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False)
    question_text = db.Column(db.String(500), nullable=False)
    question_type = db.Column(db.String(50), nullable=False)  # 'mcq', 'fill_blank', 'true_false'
    option_a = db.Column(db.String(200), nullable=True)
    option_b = db.Column(db.String(200), nullable=True)
    option_c = db.Column(db.String(200), nullable=True)
    option_d = db.Column(db.String(200), nullable=True)
    correct_answer = db.Column(db.String(200), nullable=False)  # MCQ: 'A'/'B'/'C'/'D', else exact answer

    def __repr__(self):
        return f"<Question {self.id} ({self.question_type}): {self.question_text[:30]}>"
class Result(db.Model):
    __tablename__ = 'result'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)  # total questions count at submission
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    start_time = db.Column(db.DateTime)
    end_time = db.Column(db.DateTime)
    time_taken = db.Column(db.Integer)

    user = db.relationship('User', backref=db.backref('results', lazy=True, cascade='all, delete-orphan'))
    quiz = db.relationship('Quiz', backref=db.backref('results', lazy=True, cascade='all, delete-orphan'))

    def __repr__(self):
        return f"<Result User:{self.user_id} Quiz:{self.quiz_id} Score:{self.score}/{self.total}>"
# ---------------------------- Email Utils ----------------------------

# Login required decorator (if not already defined)
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('user_id'):
            flash("Please log in to access the dashboard.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') != 'admin':
            flash("Admin access required.", "warning")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function


@app.route('/')
@login_required
def dashboard():
    user_id = session.get('user_id')
    user_role = session.get('role')
    user = User.query.get(user_id)

    search_query = request.args.get('search', '').strip()

    # Base filters for both roles
    base_filters = [
        Quiz.is_published == True,
        Quiz.deleted == False
    ]

    if user_role == 'admin':
        base_filters.append(Quiz.creator_id == user_id)

    # Add search filter if a query is entered
    if search_query:
        base_filters.append(or_(
            Quiz.title.ilike(f"%{search_query}%"),
            Quiz.description.ilike(f"%{search_query}%")
        ))

    # Query with dynamic filters
    quizzes = Quiz.query.filter(and_(*base_filters)).order_by(Quiz.created_at.desc()).all()

    return render_template('dashboard.html', quizzes=quizzes, user=user, search_query=search_query)

def send_otp_email(email, otp):
    msg = Message('Your OTP Code', sender=app.config['MAIL_USERNAME'], recipients=[email])
    msg.body = f'Your OTP for Smart quiz registration is: {otp}'
    mail.send(msg)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        # If user is verifying OTP
        if 'otp_code' in request.form:
            user_otp = request.form['otp_code']
            saved_otp = session.get('registration_otp')
            otp_timestamp = session.get('registration_otp_time', 0)
            now = time.time()

            if not saved_otp:
                flash("No OTP sent. Please fill the registration form first.", "danger")
                return redirect(url_for('register'))

            if now - otp_timestamp > 300:  # OTP valid for 5 mins
                flash("OTP expired. Please register again.", "danger")
                session.pop('registration_otp', None)
                session.pop('registration_otp_time', None)
                session.pop('registration_data', None)
                return redirect(url_for('register'))

            if user_otp == saved_otp:
                data = session.get('registration_data')
                if not data:
                    flash("Session expired. Please register again.", "danger")
                    return redirect(url_for('register'))

                existing_user = User.query.filter_by(email=data['email']).first()
                if existing_user:
                    flash("Email already registered.", "danger")
                    return redirect(url_for('register'))

                hashed_password = generate_password_hash(data['password'], method='pbkdf2:sha256')

                new_user = User(
                    name=data['name'],
                    email=data['email'],
                    password=hashed_password,
                    phone=data['phone'],
                    address=data['address'],
                    dob=datetime.strptime(data['dob'], '%Y-%m-%d').date(),
                    gender=data['gender'],
                    role='user'
                )
                db.session.add(new_user)
                db.session.commit()

                # Clear session data after successful registration
                session.pop('registration_otp', None)
                session.pop('registration_otp_time', None)
                session.pop('registration_data', None)

                send_registration_success_email(data['email'], data['name'])

                flash("Registration successful! Please login.", "success")
                return redirect(url_for('login'))
            else:
                flash("Invalid OTP. Please try again.", "danger")

                # Pass cooldown time for resend button
                otp_sent_time = session.get('registration_otp_time', 0)
                elapsed = now - otp_sent_time
                remaining = max(0, 60 - int(elapsed))
                return render_template('otp_verify.html', resend_cooldown=remaining)

        # If user clicked 'Resend OTP' button
        elif 'resend_otp' in request.form:
            email = session.get('registration_data', {}).get('email')
            if not email:
                flash("No registration in progress. Please fill the registration form first.", "danger")
                return redirect(url_for('register'))

            last_sent = session.get('registration_otp_time', 0)
            now = time.time()
            if now - last_sent < 60:
                flash("Please wait before requesting another OTP.", "warning")
                remaining = max(0, 60 - int(now - last_sent))
                return render_template('otp_verify.html', resend_cooldown=remaining)

            otp = str(random.randint(100000, 999999))
            session['registration_otp'] = otp
            session['registration_otp_time'] = now

            send_otp_email(email, otp)
            flash(f"OTP resent to {email}. Please enter the verification code.", "info")

            return render_template('otp_verify.html', resend_cooldown=60)

        # Initial registration form submission (send OTP)
        else:
            name = request.form['name']
            email = request.form['email']
            password = request.form['password']
            phone = request.form['phone']
            address = request.form['address']
            dob = request.form['dob']
            gender = request.form['gender']

            existing_user = User.query.filter_by(email=email).first()
            if existing_user:
                flash("Email already registered.", "danger")
                return redirect(url_for('register'))

            otp = str(random.randint(100000, 999999))
            session['registration_otp'] = otp
            session['registration_otp_time'] = time.time()
            session['registration_data'] = {
                'name': name,
                'email': email,
                'password': password,  # plain here but NOT saved yet to DB
                'phone': phone,
                'address': address,
                'dob': dob,
                'gender': gender,
                'role': 'user'
            }

            send_otp_email(email, otp)

            flash(f"OTP sent to {email}. Please enter the verification code.", "info")
            return render_template('otp_verify.html', resend_cooldown=60)

    # GET request
    return render_template('register.html')

@app.route('/otp_verify', methods=['GET', 'POST'])
def otp_verify():
    if request.method == 'POST':
        user_otp = request.form.get('otp')
        stored_otp = session.get('otp')
        register_data = session.get('register_data')

        if not stored_otp or not register_data:
            flash('Session expired. Please register again.', 'danger')
            return redirect(url_for('register'))

        if user_otp == stored_otp:
            # Create and save the new user
            hashed_password = generate_password_hash(register_data['password'])
            new_user = User(
                name=register_data['name'],
                email=register_data['email'],
                password=hashed_password,
                dob=register_data['dob'],
                gender=register_data['gender'],
                role='user'
            )
            db.session.add(new_user)
            db.session.commit()

            session.pop('otp', None)
            session.pop('register_data', None)

            flash('Registration successful. Please log in.', 'success')
            return redirect(url_for('login'))
        else:
            flash('Incorrect OTP. Please try again.', 'danger')

    return render_template('otp_verify.html')

@app.route('/resend_otp', methods=['POST'])
def resend_otp():
    data = request.get_json()
    email = data.get('email')
    register_data = session.get('register_data')

    if not register_data or register_data.get('email') != email:
        return jsonify({'success': False, 'message': 'Invalid session or email. Please register again.'})

    otp = ''.join(random.choices(string.digits, k=6))
    session['otp'] = otp

    # Send email
    msg = Message('SmartQuiz OTP Verification', sender=app.config['MAIL_USERNAME'], recipients=[email])
    msg.body = f'Your OTP for SmartQuiz registration is: {otp}'
    try:
        mail.send(msg)
        return jsonify({'success': True, 'message': 'OTP resent successfully.'})
    except Exception as e:
        print("Email send error:", e)
        return jsonify({'success': False, 'message': 'Failed to send OTP. Please try again.'})

def send_registration_success_email(to_email, username):
    subject = "🎉 Welcome to SmartQuiz - Registration Successful"

    html_body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; background-color: #f9fafb; padding: 20px;">
        <div style="max-width: 600px; margin: auto; background-color: #ffffff; padding: 30px; border-radius: 8px; box-shadow: 0 0 10px rgba(0,0,0,0.05);">
          <h2 style="color: #1f2937;">Hi {username},</h2>
          <p style="font-size: 16px; color: #4b5563;">🎉 Your registration on <strong>SmartQuiz</strong> was successful!</p>
          <p style="font-size: 16px; color: #4b5563;">
            You can now log in and start creating or attempting quizzes tailored for smart learning.
          </p>
          <div style="text-align: center; margin: 30px 0;">
            <a href="http://localhost:5000/login" style="background-color: #3b82f6; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-size: 16px;">
              Log in to SmartQuiz
            </a>
          </div>
          <p style="font-size: 14px; color: #6b7280;">If you didn’t register for SmartQuiz, please ignore this email.</p>
          <hr style="margin: 20px 0;">
          <p style="font-size: 13px; color: #9ca3af;">Thanks,<br>The SmartQuiz Team</p>
        </div>
      </body>
    </html>
    """

    msg = Message(subject, recipients=[to_email])
    msg.html = html_body

    try:
        mail.send(msg)
    except Exception as e:
        print("Error sending success email:", e)

def send_reset_email(to_email, reset_link):
    subject = "Password Reset Request"
    body = f"""Hi,

To reset your password, click the link below:
{reset_link}

If you did not request a password reset, please ignore this email.
"""

    msg = Message(subject=subject, recipients=[to_email], body=body)

    try:
        mail.send(msg)
    except Exception as e:
        print("Email send failed:", e)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password'].strip()

        user = User.query.filter(db.func.lower(User.email) == email).first()

        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['role'] = user.role
            session.permanent = (request.form.get('remember') == 'on')

            flash('Login successful.', 'success')
            return redirect(url_for('dashboard'))

        flash('Invalid credentials.', 'danger')

    return render_template('login.html')
@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'success')
    return redirect(url_for('login'))


@app.route('/profile')
@login_required
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])

    quizzes_created = 0
    quizzes_deleted = 0
    leaderboard = []

    if user.role == 'admin':
        # Count quizzes created and deleted by this admin user
        quizzes_created = Quiz.query.filter_by(creator_id=user.id).count()
        quizzes_deleted = Quiz.query.filter_by(creator_id=user.id, deleted=True).count()
    else:
        # For normal users, prepare leaderboard with ranks and total scores
        user_scores = (
            db.session.query(
                User.id,
                User.name,
                func.coalesce(func.sum(Result.score), 0).label('total_score')
            )
            .outerjoin(Result, User.id == Result.user_id)
            .filter(User.role != 'admin')
            .group_by(User.id)
            .order_by(func.sum(Result.score).desc())
            .all()
        )

        rank = 1
        for us in user_scores:
            leaderboard.append({
                'rank': rank,
                'user_id': us.id,
                'name': us.name,
                'score': us.total_score
            })
            rank += 1

    return render_template(
        'profile.html',
        user=user,
        quizzes_created=quizzes_created,
        quizzes_deleted=quizzes_deleted,
        leaderboard=leaderboard
    )

@app.route('/profile/edit', methods=['GET', 'POST'])
@login_required
def profile_edit():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if request.method == 'POST':
        user.name = request.form['name']
        user.phone = request.form['phone']
        user.address = request.form['address']
        user.dob = datetime.strptime(request.form['dob'], '%Y-%m-%d').date()
        user.gender = request.form['gender']
        db.session.commit()
        flash('Profile updated.', 'success')
        return redirect(url_for('profile'))
    return render_template('profile_edit.html', user=user)

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    print("forgot_password route accessed")  # Confirm route is hit

    if request.method == 'POST':
        print("POST request received")  # Confirm form is submitted

        email = request.form['email']
        print(f"Email entered: {email}")  # See the entered email

        user = User.query.filter_by(email=email).first()
        if user:
            print("User found, generating token")
            token = secrets.token_urlsafe(32)
            user.reset_token = token
            user.reset_token_expiry = datetime.utcnow() + timedelta(hours=1)
            db.session.commit()
            reset_link = url_for('reset_password', token=token, _external=True)
            print(f"Reset link: {reset_link}")
            send_reset_email(email, reset_link)
            flash('Reset link sent.', 'info')
        else:
            print("User not found")
            flash('Email not found.', 'danger')

    return render_template('forgot_password.html')
@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    user = User.query.filter_by(reset_token=token).first()
    if not user or user.reset_token_expiry < datetime.utcnow():
        flash('Invalid or expired link.', 'danger')
        return redirect(url_for('forgot_password'))
    if request.method == 'POST':
        user.password = generate_password_hash(request.form['password'])
        user.reset_token = None
        user.reset_token_expiry = None
        db.session.commit()
        flash('Password reset.', 'success')
        return redirect(url_for('login'))
    return render_template('reset_password.html')

# ---------------------------- Quiz Features ----------------------------


# Define the upload folder and allowed extensions
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/create_quiz', methods=['GET', 'POST'])
@admin_required
def create_quiz():
    if 'user_id' not in session or session.get('role') != 'admin':
        flash("Access denied.")
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        mode = request.form['mode']  # 'manual' or 'upload'

        new_quiz = Quiz(
            title=title,
            description=description,
            creator_id=session['user_id'],
            is_published=False
        )
        db.session.add(new_quiz)
        db.session.commit()

        if mode == 'manual':
            return redirect(url_for('add_question', quiz_id=new_quiz.id))

        if mode == 'upload':
            file = request.files.get('file')
            if file and file.filename.endswith('.xlsx'):
                uploads_dir = os.path.join(os.getcwd(), 'uploads')
                os.makedirs(uploads_dir, exist_ok=True)
                filepath = os.path.join(uploads_dir, file.filename)
                file.save(filepath)

                wb = openpyxl.load_workbook(filepath)
                sheet = wb.active

                for row in sheet.iter_rows(min_row=2, values_only=True):
                    # Each row must contain: question_text, option_a, option_b, option_c, option_d, correct, question_type
                    question_text, option_a, option_b, option_c, option_d, correct, question_type = row

                    question = Question(
                        quiz_id=new_quiz.id,
                        question_text=question_text,
                        option_a=option_a,
                        option_b=option_b,
                        option_c=option_c,
                        option_d=option_d,
                        correct_answer=correct,
                        question_type=question_type  # Still read from the Excel file
                    )
                    db.session.add(question)
                db.session.commit()

                flash("Quiz created with uploaded questions.", 'success')
                return redirect(url_for('dashboard'))
            else:
                flash("Invalid file format. Please upload an Excel (.xlsx) file.", 'danger')
                return redirect(url_for('create_quiz'))

    return render_template('create_quiz.html')
@app.route('/quiz/<int:quiz_id>/add_question', methods=['GET', 'POST'])
@admin_required
def add_question(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)

    if request.method == 'POST':
        # Finish & publish
        if request.form.get('finish') == 'true':
            quiz.is_published = True
            db.session.commit()
            flash('Quiz published successfully!', 'success')
            return redirect(url_for('dashboard'))

        question_type = request.form.get('question_type')
        question_text = request.form.get('question_text')
        correct_option = request.form.get('correct_option')
        print("Correct Option:", request.form.get('correct_option'))


# Default options
        option_a = option_b = option_c = option_d = None

        if question_type == 'mcq':
            option_a = request.form.get('option_a')
            option_b = request.form.get('option_b')
            option_c = request.form.get('option_c')
            option_d = request.form.get('option_d')
        elif question_type == 'fill_blank':
            pass  # only question_text and correct_option are relevant
        


# Then insert into DB
        new_question = Question(quiz_id=quiz.id,
        question_text=question_text,
        question_type=question_type,
        option_a=option_a,
       option_b=option_b,
       option_c=option_c,
       option_d=option_d,
    correct_answer=correct_option
)
        db.session.add(new_question)
        db.session.commit()

        flash('Question added successfully!', 'success')
        return redirect(request.url)

    return render_template('add_question.html', quiz=quiz)

@app.route('/take_quiz/<int:quiz_id>', methods=['GET', 'POST'])
def take_quiz(quiz_id):
    session['start_time'] = datetime.utcnow().isoformat()

    if 'user_id' not in session:
        flash("Please log in to take the quiz.", "warning")
        return redirect(url_for('login'))

    quiz = Quiz.query.get_or_404(quiz_id)
    questions = Question.query.filter_by(quiz_id=quiz_id).all()
    user_id = session['user_id']

    # ✅ Prevent multiple attempts if not allowed
    existing_result = Result.query.filter_by(user_id=user_id, quiz_id=quiz_id) \
                                  .order_by(Result.timestamp.desc()).first()
    if existing_result and not quiz.allow_retake:
        flash("You have already taken this quiz. Retakes are not allowed.", "info")
        return redirect(url_for('result', quiz_id=quiz_id))

    if request.method == 'POST':
        score = 0
        for q in questions:
            selected_answer = request.form.get(f"q_{q.id}")
            if selected_answer and check_answer(q, selected_answer):
                score += 1

        # ✅ Compute end time and get start time from session
        end_time = datetime.utcnow()
        start_time_str = session.pop('quiz_start_time', None)

        if start_time_str:
            start_time = datetime.fromisoformat(start_time_str)
        else:
            start_time = end_time  # fallback

        time_taken = (end_time - start_time).total_seconds()

        new_result = Result(
            user_id=user_id,
            quiz_id=quiz_id,
            score=score,
            timestamp=end_time,
            start_time=start_time,
            end_time=end_time,
            time_taken=time_taken
        )
        db.session.add(new_result)
        db.session.commit()

        flash("Quiz submitted successfully.", "success")
        return redirect(url_for('result', quiz_id=quiz_id))

    # ✅ Save quiz start time in session on GET
    session['quiz_start_time'] = datetime.utcnow().isoformat()

    return render_template('take_quiz.html', quiz=quiz, questions=questions)

#@app.route('/result/<int:quiz_id>')
#def show_result(quiz_id):
   # if 'user_id' not in session:
    #    flash("Please log in to view the result.", "warning")
      #  return redirect(url_for('login'))

    #result = Result.query.filter_by(user_id=session['user_id'], quiz_id=quiz_id).order_by(Result.timestamp.desc()).first()
    #quiz = Quiz.query.get_or_404(quiz_id)
    #questions = Question.query.filter_by(quiz_id=quiz_id).all()

    #if not result:
       # flash("No result found for this quiz.", "warning")
        #return redirect(url_for('dashboard'))

    #return render_template('result.html', result=result, score=result.score, total=len(questions), quiz=quiz)


@app.route('/quiz/<int:quiz_id>/delete', methods=['GET', 'POST'])
@admin_required
def delete_quiz(quiz_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Unauthorized access', 'danger')
        return redirect(url_for('dashboard'))

    quiz = Quiz.query.get_or_404(quiz_id)

    # Only the creator (admin) can delete their quiz
    if quiz.creator_id != session.get('user_id'):
        flash('You can only delete your own quizzes.', 'warning')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        try:
            # Delete all questions linked to this quiz first to avoid FK constraint errors
            Question.query.filter_by(quiz_id=quiz.id).delete()

            # Now delete the quiz itself
            db.session.delete(quiz)
            db.session.commit()
            flash('Quiz and all its questions were deleted successfully.', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error deleting quiz: {str(e)}', 'danger')

        return redirect(url_for('dashboard'))

    # GET: show confirmation page before deleting
    return render_template('confirm_delete.html', quiz=quiz)
@app.route('/quiz/<int:quiz_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    questions = Question.query.filter_by(quiz_id=quiz_id).all()

    if request.method == 'POST':
        # ✅ Update quiz metadata and all questions
        if 'update_existing' in request.form:
            quiz.title = request.form.get('title')
            quiz.description = request.form.get('description')
            quiz.allow_retake = 'allow_retake' in request.form
            quiz.is_published = 'is_published' in request.form
            db.session.commit()
            flash('Quiz info updated successfully!', 'success')
            return redirect(url_for('edit_quiz', quiz_id=quiz.id))

        # ✅ Save individual edited question
        elif 'save_question' in request.form:
            q_id = request.form.get('question_id')
            question = Question.query.get_or_404(q_id)
            question_text = request.form.get('question_text')
            correct_answer = request.form.get('correct_answer')

            if question.question_type == 'mcq':
                question.option_a = request.form.get('option_a')
                question.option_b = request.form.get('option_b')
                question.option_c = request.form.get('option_c')
                question.option_d = request.form.get('option_d')
                question.correct_answer = correct_answer
            elif question.question_type == 'fill_blank':
                question.correct_answer = correct_answer
            question.question_text = question_text
            db.session.commit()
            flash('Question updated successfully!', 'success')
            return redirect(url_for('edit_quiz', quiz_id=quiz.id))

        # ✅ Add a new question
        elif 'question_type' in request.form:
            q_type = request.form.get('question_type')
            question_text = request.form.get('question_text')
            if q_type == 'mcq':
                correct_answer = request.form.get('correct_option')
                new_question = Question(
                    quiz_id=quiz.id,
                    question_type='mcq',
                    question_text=question_text,
                    option_a=request.form.get('option_a'),
                    option_b=request.form.get('option_b'),
                    option_c=request.form.get('option_c'),
                    option_d=request.form.get('option_d'),
                    correct_answer=correct_answer
                )
            elif q_type == 'fill_blank':
                correct_answer = request.form.get('correct_answer_blank')
                print("New question type:", q_type)
                print("Correct answer received:", correct_answer)
                new_question = Question(
                    quiz_id=quiz.id,
                    question_type='fill_blank',
                    question_text=question_text,
                    correct_answer=correct_answer
                )
            db.session.add(new_question)
            db.session.commit()
            flash('New question added!', 'success')
            return redirect(url_for('edit_quiz', quiz_id=quiz.id))

        # ✅ Finish and publish quiz
        elif 'finish' in request.form:
            quiz.is_published = True
            db.session.commit()
            flash('Quiz updated and published!', 'success')
            return redirect(url_for('dashboard'))

    return render_template('edit_quiz.html', quiz=quiz, questions=questions)

def check_answer(question, user_answer):
    correct_answer = question.correct_answer

    if not user_answer or not correct_answer:
        return False

    user_answer = str(user_answer).strip().lower()
    correct_answer = str(correct_answer).strip().lower()
    qtype = (question.question_type or '').lower()

    print(f"QID: {question.id}, Type: {qtype}, User: '{user_answer}', Correct: '{correct_answer}'")  # Debug line

    if qtype == 'mcq':
        return user_answer == correct_answer

    elif qtype == 'true_false':
        truth_map = {'true': 'true', '1': 'true', 'false': 'false', '0': 'false'}
        return truth_map.get(user_answer) == truth_map.get(correct_answer)

    elif qtype == 'fill_blank':
        return user_answer == correct_answer

    else:
        return False


@app.route('/result/<int:quiz_id>')
def result(quiz_id):
    user_id = session.get('user_id')
    if not user_id:
        flash("Please log in to view results.", "warning")
        return redirect(url_for('login'))

    quiz = Quiz.query.get_or_404(quiz_id)

    user_results = Result.query.filter_by(user_id=user_id, quiz_id=quiz_id).order_by(Result.timestamp.desc()).all()

    if not user_results:
        flash("You haven't attempted this quiz yet.", "info")
        return redirect(url_for('dashboard'))

    # Convert timestamps to IST (optional)
    for res in user_results:
        res.timestamp_ist = res.timestamp + timedelta(hours=5, minutes=30) if res.timestamp else None
        res.start_time = res.start_time + timedelta(hours=5, minutes=30) if res.start_time else None
        res.end_time = res.end_time + timedelta(hours=5, minutes=30) if res.end_time else None

    latest_result = user_results[0]

    total_questions = latest_result.total if latest_result.total and latest_result.total > 0 else \
                      Question.query.filter_by(quiz_id=quiz_id).count()

    score = latest_result.score or 0
    percentage = (score / total_questions) * 100 if total_questions > 0 else 0

    # Build user_answers list with details for AI prompt
    #attempts = UserAnswer.query.filter_by(user_id=user_id, quiz_id=quiz_id).all()
    #user_answers = []

    #for attempt in attempts:
        #question = Question.query.get(attempt.question_id)
        #user_answers.append({
            #"question": question.question_text,
            #"user_answer": attempt.selected_answer,
            #"correct_answer": question.correct_answer
        #})

    # Generate AI feedback
   # ai_feedback = get_ai_feedback(score, total_questions, user_answers=user_answers)

    return render_template(
        'result.html',
        quiz=quiz,
        result=latest_result,
        score=score,
        total_questions=total_questions,
        attempt_history=user_results,
        percentage=percentage
    )
@app.route('/submit_quiz/<int:quiz_id>', methods=['POST'])
@login_required
def submit_quiz(quiz_id):
    user_id = session.get('user_id')
    if not user_id:
        flash("Please log in to submit a quiz.", "warning")
        return redirect(url_for('login'))

    quiz = Quiz.query.get_or_404(quiz_id)
    questions = Question.query.filter_by(quiz_id=quiz_id).all()
    score = 0
    total_questions = len(questions)  # count total questions

    for question in questions:
        user_answer = request.form.get(f'q_{question.id}')
        if user_answer and check_answer(question, user_answer):
            score += 1

    start_time = session.get('start_time')
    end_time = datetime.utcnow()
    time_taken = None

    if start_time:
        # Convert start_time string back to datetime object
        start_time_dt = parser.parse(start_time) if isinstance(start_time, str) else start_time
        time_taken = int((end_time - start_time_dt).total_seconds())
    else:
        start_time_dt = None

    # Save result with timing info
    result = Result(
        user_id=user_id,
        quiz_id=quiz_id,
        score=score,
        total=total_questions,
        timestamp=end_time,
        start_time=start_time_dt,
        end_time=end_time,
        time_taken=time_taken
    )
    db.session.add(result)
    db.session.commit()

    # Clear start_time from session after submission
    session.pop('start_time', None)

    flash(f"You scored {score} out of {total_questions}.", "success")
    return redirect(url_for('result', quiz_id=quiz_id))
@app.route('/quizzes')
@login_required
def quiz_list():
    user_id = session.get('user_id')
    user = User.query.get(user_id)

    if user.role == 'admin':
        # Admin: show quizzes created by them (including unpublished if needed)
        quizzes = Quiz.query.filter_by(creator_id=user_id, deleted=False).all()
    else:
        # Normal user: show only published, not deleted quizzes they haven't attempted yet
        attempted_quiz_ids = db.session.query(Result.quiz_id).filter(Result.user_id == user_id).subquery()

        quizzes = Quiz.query.filter(
            Quiz.is_published == True,
            Quiz.deleted == False,
            ~Quiz.id.in_(attempted_quiz_ids)
        ).all()

    return render_template('quiz_list.html', quizzes=quizzes)

@app.route('/my_results')
@login_required
def my_results():
    user_id = session.get('user_id')
    if not user_id:
        flash("Please log in to view your results.", "warning")
        return redirect(url_for('login'))
    
    # Get all distinct quiz_ids that user attempted
    quiz_ids = db.session.query(Result.quiz_id).filter_by(user_id=user_id).distinct()
    
    results = []
    for quiz_id_tuple in quiz_ids:
        quiz_id = quiz_id_tuple[0]
        quiz = Quiz.query.get(quiz_id)
        if quiz:
            # Get latest result for this quiz by this user
            latest_result = Result.query.filter_by(user_id=user_id, quiz_id=quiz_id)\
                                       .order_by(Result.timestamp.desc()).first()
            if latest_result:
                results.append({
                    'quiz': quiz,
                    'score': latest_result.score,
                    'total': latest_result.total,
                    'timestamp': latest_result.timestamp
                })

    return render_template('my_results.html', results=results)

@app.route('/user_list')
@admin_required  # optional: if only admins can view this page
def user_list():
    users = db.session.query(User).join(Result).distinct().all()
    return render_template('user_list.html', users=users)

@app.route('/admin/analytics')
@login_required
def admin_analytics():
    # Total users
    total_users = db.session.query(func.count(User.id)).scalar() or 0

    # Total quizzes created by this admin (not deleted)
    total_quizzes = db.session.query(func.count(Quiz.id)).filter(
        Quiz.deleted == False,
        Quiz.creator_id == session['user_id']  # ✅ fixed
    ).scalar() or 0

    # Most attempted quizzes created by this admin (top 5)
    most_attempted = db.session.query(
        Quiz.title,
        func.count(Result.id).label('attempt_count')
    ).join(Result, Result.quiz_id == Quiz.id)\
     .filter(
         Quiz.deleted == False,
         Quiz.creator_id == session['user_id']  # ✅ fixed
     )\
     .group_by(Quiz.id)\
     .order_by(desc('attempt_count'))\
     .limit(5).all()

    quiz_titles = [q[0] for q in most_attempted]
    quiz_attempts = [q[1] for q in most_attempted]

    # User gender distribution
    gender_counts = db.session.query(User.gender, func.count(User.id)).group_by(User.gender).all()
    genders = [g[0] for g in gender_counts]
    gender_values = [g[1] for g in gender_counts]

    # Average time taken per quiz created by this admin (top 5)
    avg_times = db.session.query(
        Quiz.title,
        func.avg(Result.time_taken).label('avg_time')
    ).join(Result, Result.quiz_id == Quiz.id)\
     .filter(
         Quiz.deleted == False,
         Quiz.creator_id == session['user_id']  # ✅ fixed
     )\
     .group_by(Quiz.id)\
     .order_by(desc('avg_time'))\
     .limit(5).all()

    avg_time_titles = [q[0] for q in avg_times]
    avg_time_values = [round(q[1], 1) for q in avg_times]

    # User role distribution
    role_counts = db.session.query(User.role, func.count(User.id)).group_by(User.role).all()
    roles = [r[0] for r in role_counts]
    role_values = [r[1] for r in role_counts]

    return render_template('analytics.html',
                           total_users=total_users,
                           total_quizzes=total_quizzes,
                           most_attempted=most_attempted,
                           quiz_titles=quiz_titles,
                           quiz_attempts=quiz_attempts,
                           genders=genders,
                           gender_values=gender_values,
                           avg_time_titles=avg_time_titles,
                           avg_time_values=avg_time_values,
                           roles=roles,
                           role_values=role_values)

@app.route('/user_analytics')
@login_required
def user_analytics():
    user_id = session.get('user_id')

    if not user_id:
        return redirect(url_for('login'))

    # Total number of attempts by user
    total_attempts = Result.query.filter_by(user_id=user_id).count()

    # Average score (%)
    avg_score = db.session.query(
        func.avg(Result.score * 100.0 / Result.total)
    ).filter(Result.user_id == user_id).scalar()
    avg_score = round(avg_score or 0, 2)

    # Best score
    best_score = db.session.query(
        func.max(Result.score * 100.0 / Result.total)
    ).filter(Result.user_id == user_id).scalar()
    best_score = round(best_score or 0, 2)

    # All quiz attempts by the user, latest first
    all_attempts = Result.query.filter_by(user_id=user_id) \
        .order_by(Result.timestamp.desc()).all()

    return render_template('user_analytics.html',
                           total_attempts=total_attempts,
                           avg_score=avg_score,
                           best_score=best_score,
                           all_attempts=all_attempts)
# ---------------------------- Support Pages ----------------------------

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/help')
def help_page():
    user_role = session.get('role')  # or fetch from database if not in session
    return render_template('help.html', user_role=user_role)
@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        message = request.form['message']

        # Find the first admin (can modify to target a specific admin later)
        admin_user = User.query.filter_by(role='admin').first()

        if admin_user:
            admin_email = admin_user.email

            msg = Message(
                'New Feedback from SmartQuiz Contact Form',
                sender=SMTP_USERNAME,
                recipients=[admin_email]
            )
            msg.body = f"From: {name}\nEmail: {email}\n\nMessage:\n{message}"
            try:
                mail.send(msg)
                flash("Thank you for your feedback! We'll get back to you soon.", "success")
            except Exception as e:
                print("Error sending feedback email:", e)
                flash("There was a problem sending your feedback. Please try again later.", "danger")
        else:
            flash("No admin found to send the feedback to.", "warning")

        # Render contact page again to allow further submissions
        return redirect(url_for('contact'))

    return render_template('contact.html')
# ---------------------------- Run ----------------------------

@app.route('/ask-ai', methods=['GET'])
def ask_ai():
    user_question = request.args.get('question')
    ai_response = None

    if user_question:
        url = "https://open-ai21.p.rapidapi.com/conversationllama"
        payload = {
            "messages": [
                {
                    "role": "user",
                    "content": user_question
                }
            ],
            "web_access": False
        }
        headers = {
            "x-rapidapi-key": "c705a0ba36msh479f2b7a7c576cbp127feajsnb9806bcdf627",
            "x-rapidapi-host": "open-ai21.p.rapidapi.com",
            "Content-Type": "application/json"
        }

        try:
            response = requests.post(url, json=payload, headers=headers)
            data = response.json()
            ai_response = data.get("result", "No response from AI.")
        except Exception as e:
            ai_response = f"Error: {str(e)}"

    return render_template('ask_ai.html', ai_response=ai_response, user_question=user_question)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
