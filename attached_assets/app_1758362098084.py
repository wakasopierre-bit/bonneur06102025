from datetime import datetime
import random
from flask import Flask, abort, render_template, request, redirect, flash, session, url_for, jsonify
import joblib
from sklearn.calibration import LabelEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from payment import HdevPayment
import pandas as pd
import csv
from io import StringIO
from flask import Response, request, render_template
#

app = Flask(__name__)
app.config['DATABASE'] = 'furniture_ecommerce.db'
app.secret_key = 'your_secret_key'

def get_db_connection():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row  
    return conn

def create_tables():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL
    )''')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS survey_responses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        communication_preference TEXT NOT NULL,
        payment_preference TEXT NOT NULL,
        product_quality TEXT NOT NULL,
        delivery_experience TEXT NOT NULL,
        payment_process TEXT NOT NULL,
        customer_support TEXT NOT NULL,
        main_issue TEXT NOT NULL,
        improvement_suggestion TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    
    cursor.execute('''CREATE TABLE IF NOT EXISTS clients_purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_name TEXT NOT NULL,
        client_address TEXT NOT NULL,
        phone_number TEXT NOT NULL,
        product_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        amount REAL NOT NULL,
        purchase_date TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products (id)
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL,
        quantity INTEGER NOT NULL,
        cooperative_id INTEGER NOT NULL,
        description TEXT NOT NULL,
        image_url TEXT,
        FOREIGN KEY (cooperative_id) REFERENCES users (id)
    )''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        product_id INTEGER,
        quantity INTEGER,
        total_price REAL,
        delivery_address TEXT,
        phone_number TEXT,  -- Add phone number column
        status TEXT DEFAULT 'Pending',  -- Status column with default value
        transaction_id TEXT DEFAULT NULL,
        transaction_ref TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id),
        FOREIGN KEY (product_id) REFERENCES products (id)
    )
    ''')


    # Insert default accounts if no users exist
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        default_accounts = [
            ('agakiriro', 'agakiriro@gmail.com', 'agakiriro@2024!', 'admin'),
            ('ernestine', 'ernestine@gmail.com', 'ernestine@2024!', 'cooperative'),
            ('john', 'john@gmail.com', 'john@2024!', 'client')
        ]
        cursor.executemany('INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)',
                           [(username, email, generate_password_hash(password), role) for username, email, password, role in default_accounts]) 

    conn.commit()
    conn.close()

with app.app_context():
    create_tables()


@app.route('/')
def home():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()
    conn.close()
    return render_template('index.html', products=products)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        role = request.form['role']

        # Check if passwords match
        if password != confirm_password:
            flash('Passwords do not match', 'error')
            return redirect('/register')

        # Set the approved status based on the role
        approved = 1 if role == 'client' else 0

        # Check if username or email already exists
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ? OR email = ?", (username, email))
        existing_user = cursor.fetchone()
        if existing_user:
            flash('Username or Email already exists', 'error')
            conn.close()
            return redirect('/register')

        # Insert the new user into the database
        cursor.execute(
            "INSERT INTO users (username, email, password, role, approved) VALUES (?, ?, ?, ?, ?)",
            (username, email, generate_password_hash(password), role, approved)
        )
        conn.commit()
        conn.close()

        flash('Registration successful! You can now log in.', 'success')
        return redirect('/login')

    return render_template('register.html')


from flask import redirect, render_template, session

@app.route('/dashboard')
def dashboard():
    if 'user_id' in session:
        role = session.get('role')
        if role == 'admin':
            return redirect('/admin_dashboard')
        elif role == 'cooperative':
            return redirect('/cooperative_dashboard')
        elif role == 'client':
            return redirect('/client_dashboard')
    return redirect('/login')

from flask import render_template, request, redirect, flash
@app.route('/admin_dashboard', methods=['GET', 'POST'])
def admin_dashboard():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Fetch users with 'role' not equal to 'client' (i.e., cooperative)
    cursor.execute('SELECT * FROM users WHERE role != "client"')
    users = cursor.fetchall()

    # Handle form submissions for actions
    if request.method == 'POST':
        action = request.form['action']
        user_id = request.form['user_id']

        if not user_id:
            flash("User ID is missing!", "error")
            return redirect('/admin_dashboard')

        try:
            if action == 'approve':
                cursor.execute('UPDATE users SET approved = 1 WHERE id = ?', (user_id,))
                conn.commit()

                # Fetch the user's email after approval
                cursor.execute('SELECT email FROM users WHERE id = ?', (user_id,))
                user_email = cursor.fetchone()['email']
                
                # Send email upon approval
                send_email(user_email, "Your account has been approved!", "Congratulations! Your account has been approved.")

                flash('User approved successfully!', 'success')

            elif action == 'reject':
                cursor.execute('UPDATE users SET approved = 0 WHERE id = ?', (user_id,))
                conn.commit()
                flash('User rejected successfully!', 'error')

            elif action == 'reset_password':
                cursor.execute('UPDATE users SET password = "defaultpassword" WHERE id = ?', (user_id,))
                conn.commit()
                flash('Password reset successfully!', 'success')

            elif action == 'delete':
                cursor.execute('DELETE FROM users WHERE id = ?', (user_id,))
                conn.commit()
                flash('User deleted successfully!', 'error')

            else:
                flash('Invalid action selected!', 'error')

        except Exception as e:
            flash(f"An error occurred while processing the request: {e}", "error")
            print(f"Error: {e}")

        # Re-fetch users after making changes to reflect the updates in the table
        cursor.execute('SELECT * FROM users WHERE role != "client"')
        users = cursor.fetchall()
        
        return render_template('admin_dashboard.html', users=users)

    conn.close()
    return render_template('admin_dashboard.html', users=users)


def send_email(to, subject, message):
    try:
        msg = Message(subject, sender=app.config['MAIL_USERNAME'], recipients=[to])
        msg.body = message
        mail.send(msg)
        flash(f"Email sent to {to} successfully!", "success")
    except Exception as e:
        flash(f"Failed to send email to {to}: {e}", "error")
        print(f"Email error for {to}: {e}")


@app.route('/cooperative_dashboard')
def cooperative_dashboard():
    if 'user_id' not in session:
        return redirect('/login')

    cooperative_id = session.get('user_id')
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Fetch products where the cooperative_id matches the logged-in cooperative
        cursor.execute('SELECT * FROM products WHERE cooperative_id = ?', (cooperative_id,))
        products = cursor.fetchall()

        # Fetch revenue and sales data for this cooperative
        cursor.execute('''
            SELECT SUM(clients_purchases.amount) AS total_revenue
            FROM clients_purchases
            JOIN products ON clients_purchases.product_id = products.id
            WHERE products.cooperative_id = ?
        ''', (cooperative_id,))
        total_revenue = cursor.fetchone()[0] or 0

        cursor.execute('SELECT COUNT(DISTINCT client_name) FROM clients_purchases WHERE product_id IN (SELECT id FROM products WHERE cooperative_id = ?)', (cooperative_id,))
        total_clients = cursor.fetchone()[0]

        cursor.execute('''
            SELECT SUM(clients_purchases.amount) AS todays_sales
            FROM clients_purchases
            JOIN products ON clients_purchases.product_id = products.id
            WHERE DATE(clients_purchases.purchase_date) = DATE('now')
            AND products.cooperative_id = ?
        ''', (cooperative_id,))
        todays_sales = cursor.fetchone()[0] or 0

        # Fetch the latest purchases
        cursor.execute('SELECT * FROM clients_purchases WHERE product_id IN (SELECT id FROM products WHERE cooperative_id = ?) LIMIT 10', (cooperative_id,))
        sales = cursor.fetchall()

        # Processing data for trends
        df = pd.DataFrame(sales, columns=['id', 'client_name', 'client_address', 'phone_number', 
                                          'product_id', 'product_name', 'quantity', 'amount', 'purchase_date'])
        df['purchase_date'] = pd.to_datetime(df['purchase_date'], format='%Y-%m-%d %H:%M:%S')
        client_trends = df.groupby('client_name')['amount'].sum().reset_index()
        client_trends = client_trends.sort_values(by='amount', ascending=False)
        product_trends = df.groupby('product_name')['quantity'].sum().reset_index()
        product_trends = product_trends.sort_values(by='quantity', ascending=False)

        top_5_customers = client_trends.head(5).to_dict(orient='records')
        top_3_products = product_trends.head(3).to_dict(orient='records')

        conn.close()
        return render_template(
            'cooperative_dashboard.html',
            products=products,
            total_products=len(products),
            total_revenue=total_revenue,
            total_clients=total_clients,
            todays_sales=todays_sales,
            sales=sales,
            top_5_customers=top_5_customers,
            top_3_products=top_3_products  
        )
    except Exception as e:
        print(f"Error loading cooperative dashboard: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/products')
def product_page():
    return render_template('products.html', products=products)

@app.route('/buy/<int:product_id>', methods=['POST'])
def buy_product(product_id):
    session['product_id'] = product_id
    session['quantity'] = request.form['quantity']
    session['delivery_address'] = request.form['delivery_address']
    session['phone_number'] = request.form['phone_number']  
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return redirect(url_for('order_confirmation', product_id=product_id))

@app.route('/cancel_order/<int:order_id>', methods=['POST'])
def cancel_order(order_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''UPDATE orders SET status = 'Cancelled' WHERE id = ?''', (order_id,))
    conn.commit()
    conn.close()
    flash('Order has been cancelled successfully!', 'success')
    return redirect(url_for('orders'))  


from werkzeug.security import check_password_hash
import logging  
logging.basicConfig(level=logging.DEBUG)

from flask_mail import Mail, Message
from werkzeug.utils import redirect
import smtplib

# Configure Flask-Mail
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'uwasedamztoni@gmail.com'  
app.config['MAIL_PASSWORD'] = 'omyg pbec hxbb fdia'        
mail = Mail(app)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        try:
            # Establish database connection
            conn = get_db_connection()
            cursor = conn.cursor()

            # Fetch user with the provided username
            cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
            user = cursor.fetchone()

            if user and check_password_hash(user['password'], password):  # Check hashed password
                # Check if the user is a cooperative and requires approval
                if user['role'] == 'cooperative' and user['approved'] == 0:
                    flash("Please, wait for admin approval.", "error")
                    send_email_notifications(user['email'], user['username'])  # Send email notifications
                    return redirect(url_for('login'))

                # Set session data
                session['user_id'] = user['id']
                session['username'] = user['username']
                session['role'] = user['role']

                # Check if there's an ongoing order (product and quantity stored in the session)
                if 'product_id' in session and 'quantity' in session:
                    return redirect(url_for('order_confirmation', product_id=session['product_id']))

                # Redirect to the main dashboard based on the user role
                if user['role'] == 'admin':
                    return redirect(url_for('admin_dashboard'))
                elif user['role'] == 'cooperative':
                    return redirect(url_for('cooperative_dashboard'))
                elif user['role'] == 'client':
                    return redirect(url_for('client_dashboard'))
                else:
                    flash("User role is not recognized.", "error")
                    return redirect(url_for('login'))

            flash("Invalid username or password", "error")
            return redirect(url_for('login'))

        except Exception as e:
            flash(f"An error occurred: {e}", "error")
            return redirect(url_for('login'))

    return render_template('login.html')

def send_email_notifications(vendor_email, vendor_username):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Retrieve admin email(s) from the database
        cursor.execute("SELECT email FROM users WHERE role = 'admin'")
        admin_emails = [row['email'] for row in cursor.fetchall()]

        if not admin_emails:
            print("No admin email found in the database.")
            return

        # Email to Vendor
        vendor_msg = Message(
            "Your Account Registration is Pending Approval",
            sender=app.config['MAIL_USERNAME'],
            recipients=[vendor_email]
        )
        vendor_msg.body = f"Hello {vendor_username},\n\nYour cooperative account is pending approval. Please wait for the admin to review your application."
        mail.send(vendor_msg)

        # Email to Admin(s)
        admin_msg = Message(
            "New Cooperative Account Pending Approval",
            sender=app.config['MAIL_USERNAME'],
            recipients=admin_emails
        )
        admin_msg.body = f"Hello Admin,\n\nA new cooperative account with username '{vendor_username}' is pending approval. Please review and approve the application."
        mail.send(admin_msg)

    except Exception as e:
        print(f"Failed to send email: {e}")

    finally:
        conn.close()


@app.route('/client_dashboard')
def client_dashboard():
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session.get('user_id')
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Fetch client purchases specific to the logged-in user
        cursor.execute('SELECT * FROM clients_purchases WHERE client_name = ?', (user_id,))
        purchases = cursor.fetchall()

        conn.close()
        return render_template('client_dashboard.html', purchases=purchases)
    except Exception as e:
        print(f"Error loading client dashboard: {e}")
        return jsonify({"error": str(e)}), 500



@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('role', None)
    return redirect('/')

@app.route('/add_product', methods=['POST'])
def add_product():
    # Retrieve the cooperative_id from the session, assuming the user is logged in
    cooperative_id = session.get('user_id')
    
    if not cooperative_id:
        flash("You need to log in first.", "error")
        return redirect(url_for('login'))

    # Retrieve product details from the form
    name = request.form['name']
    price = request.form['price']
    quantity = request.form['quantity']
    description = request.form['description']
    image_url = request.form['image_url']

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO products (name, price, quantity, description, image_url, cooperative_id) VALUES (?, ?, ?, ?, ?, ?)",
                   (name, price, quantity, description, image_url, cooperative_id))
    conn.commit()
    conn.close()

    flash('Product added successfully!', 'success')
    return redirect(url_for('manage_products'))


def add_product_to_db(product_name, price, quantity, description, image_url, cooperative_id):
    try:
        connection = get_db_connection()  
        cursor = connection.cursor()
        query = '''INSERT INTO products (name, price, quantity, description, image_url, cooperative_id) 
                   VALUES (?, ?, ?, ?, ?, ?)'''
        cursor.execute(query, (product_name, price, quantity, description, image_url, cooperative_id))
        connection.commit()
        return True
    except Exception as e:
        print(f"Error: {e}")
        return False
    finally:
        cursor.close()
        connection.close()


# The function below doesn't need a change, as it assumes the cooperative_id is passed directly.
def get_all_products():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM products')
    products = cursor.fetchall()  
    conn.close()
    return products


# Add product without cooperative_id
def add_product(name, price, quantity, description, image_url):
    cooperative_id = session.get('user_id')  # Retrieve cooperative_id from session
    if not cooperative_id:
        raise Exception("User not logged in. Unable to assign cooperative_id.")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO products (name, price, quantity, description, image_url, cooperative_id) VALUES (?, ?, ?, ?, ?, ?)",
                   (name, price, quantity, description, image_url, cooperative_id))
    conn.commit()
    conn.close()


def get_product(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    product = cursor.fetchone()
    conn.close()
    return product


def update_product(product_id, name, price, quantity, description, image_url):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''UPDATE products SET name = ?, price = ?, quantity = ?, description = ?, image_url = ? 
                      WHERE id = ?''', 
                   (name, price, quantity, description, image_url, product_id))
    conn.commit()
    conn.close()


import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

GMAIL_USER = 'uwasedamztoni@gmail.com'
GMAIL_PASSWORD = 'omyg pbec hxbb fdia'

def send_email(subject, message, recipient):
    """Send an email using Gmail."""
    try:
        msg = MIMEMultipart()
        msg['From'] = GMAIL_USER
        msg['To'] = recipient
        msg['Subject'] = subject
        msg.attach(MIMEText(message, 'plain'))

        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(GMAIL_USER, GMAIL_PASSWORD)
        server.sendmail(GMAIL_USER, recipient, msg.as_string())
        server.quit()
        print("Email sent successfully.")
    except Exception as e:
        print(f"Error sending email: {e}")


@app.route('/manage_products', methods=['GET', 'POST'])
def manage_products():
    # Get the user ID from the session
    user_id = session.get('user_id')
    
    if not user_id:
        flash("You need to log in first.", "error")
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()

    # Retrieve the user role and cooperative_id
    cursor.execute("""
        SELECT role, 
               CASE 
                   WHEN role = 'cooperative' THEN id 
                   ELSE NULL 
               END as cooperative_id
        FROM users 
        WHERE id = ?
    """, (user_id,))
    user = cursor.fetchone()

    if not user:
        flash("User not found.", "error")
        return redirect(url_for('login'))

    user_role = user[0]
    cooperative_id = user_id  
    print(cooperative_id)

    if cooperative_id is None:
        flash("Only cooperatives can manage products.", "error")
        return redirect(url_for('index'))  # or wherever you want to redirect non-cooperative users

    if request.method == 'POST':
        try:
            # Retrieve product details from the form
            product_name = request.form['product_name']
            price = float(request.form['price'])
            quantity = int(request.form['quantity'])
            description = request.form['description']
            image_url = request.form['image_url']
            cooperative_id = session.get('user_id')

            # Insert the new product directly into the database
            cursor.execute('''
                INSERT INTO products (cooperative_id, name, price, quantity, description, image_url)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (cooperative_id, product_name, price, quantity, description, image_url))
            
            conn.commit()  # Commit the transaction

            # Print the inserted product details along with cooperative_id
            print(f"Inserted product: Cooperative ID={cooperative_id}, Name={product_name}, Price={price}, Quantity={quantity}, Description={description}, Image URL={image_url}")

            flash('Product added successfully!', 'success')
            
        except ValueError as e:
            flash("Invalid input values. Please check your form entries.", "error")
        except Exception as e:
            flash(f"An error occurred while adding the product: {str(e)}", "error")

    # Fetch products for the cooperative from the database
    cursor.execute("""
        SELECT * FROM products 
        WHERE cooperative_id = ?
        ORDER BY name
    """, (cooperative_id,))
    
    products = cursor.fetchall()

    # Send email notifications for low inventory or out-of-stock products
    owner_email = 'uwasedamztoni@gmail.com'
    for product in products:
        if product[3] < 5 and product[3] > 0:
            subject = f"Low Inventory Warning: {product[1]}"
            message = (f"The product '{product[1]}' has a low inventory.\n"
                      f"Current Quantity: {product[3]}.\n"
                      f"Please restock to avoid running out.")
            send_email(subject, message, owner_email)
        elif product[3] == 0:
            subject = f"Product Out of Stock: {product[1]}"
            message = (f"The product '{product[1]}' is out of stock.\n"
                      f"Please restock immediately.")
            send_email(subject, message, owner_email)

    conn.close()
    return render_template('manage_products.html', products=products)





@app.route('/edit_product/<int:product_id>', methods=['GET', 'POST'])
def edit_product(product_id):
    product = get_product(product_id)
    
    if request.method == 'POST':
        product_name = request.form['product_name']
        price = request.form['price']
        quantity = request.form['quantity']
        description = request.form['description']
        image_url = request.form['image_url']
        update_product(product_id, product_name, price, quantity, description, image_url)
        flash('Product updated successfully!', 'success')
        return redirect(url_for('manage_products'))  
    return render_template('edit_product.html', product=product)

@app.route('/delete_product/<int:product_id>', methods=['POST'])
def delete_product(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('manage_products'))

@app.route('/delete_product_manage/<int:product_id>', methods=['POST'])
def delete_product_manage(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('cooperative_dashboard'))

@app.route('/view_orders')
def view_orders():
    # Retrieve user_id from session (assuming the user is logged in)
    user_id = session.get('user_id')
    if not user_id:
        flash("You need to log in first.", "error")
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()

    # Retrieve the cooperative_id associated with the user (assuming the user is a cooperative)
    cursor.execute("SELECT role, id FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        flash("User not found.", "error")
        return redirect(url_for('login'))

    user_role = user['role']
    cooperative_id = user['id'] if user_role == 'cooperative' else None

    # Fetch all orders along with the product and owner's details
    if cooperative_id:
        # If the user is a cooperative, filter orders related to their products
        cursor.execute('''
            SELECT 
                orders.id AS order_id,
                orders.product_id,
                products.description AS product_name,
                orders.quantity,
                orders.total_price,
                orders.delivery_address,
                orders.phone_number,
                orders.status,
                orders.transaction_id,
                orders.transaction_ref,
                orders.created_at,
                users.username AS owner_username,
                users.email AS owner_email
            FROM orders
            LEFT JOIN users ON orders.user_id = users.id
            LEFT JOIN products ON orders.product_id = products.id
            WHERE products.cooperative_id = ?
        ''', (cooperative_id,))
    else:
        # If the user is not a cooperative, fetch all orders
        cursor.execute('''
            SELECT 
                orders.id AS order_id,
                orders.product_id,
                products.description AS product_name,
                orders.quantity,
                orders.total_price,
                orders.delivery_address,
                orders.phone_number,
                orders.status,
                orders.transaction_id,
                orders.transaction_ref,
                orders.created_at,
                users.username AS owner_username,
                users.email AS owner_email
            FROM orders
            LEFT JOIN users ON orders.user_id = users.id
            LEFT JOIN products ON orders.product_id = products.id
        ''')

    orders = cursor.fetchall()
    conn.close()

    return render_template('view_orders.html', orders=orders)



@app.route('/orders')
def orders():
    if 'user_id' not in session:
        flash('You must be logged in to view your orders.', 'error')
        return redirect('/login')
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT orders.*, products.description AS product_name FROM orders JOIN products ON orders.product_id = products.id WHERE orders.user_id = ?', (session['user_id'],))
    orders = cursor.fetchall()
    conn.close()
    return render_template('orders.html', orders=orders)


@app.route('/set_adjusted_price', methods=['POST'])
def set_adjusted_price():
    adjusted_price = request.json.get('adjusted_price')
    session['adjusted_price'] = adjusted_price
    return jsonify({"status": "success", "adjusted_price": adjusted_price})


@app.route('/order_confirmation/<int:product_id>', methods=['GET', 'POST'])
def order_confirmation(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    product = cursor.fetchone()  
    phone_number = None

    # Check if an adjusted price is available in the session
    adjusted_price = session.get('adjusted_price')  

    if request.method == 'POST':
        quantity = session.get('quantity')  
        delivery_address = session.get('delivery_address')  
        phone_number = session.get('phone_number')  

        # Use the adjusted price if available, otherwise use the product's default price
        product_price = float(adjusted_price) if adjusted_price else float(product['price'])  
        total_price = product_price * int(quantity)   
        total_price = round(total_price)
        transaction_ref = random.randint(100000, 999999)
        transaction_ref = 'farmat' + str(transaction_ref)
        
        HdevPayment.set_api_id('HDEV-77cf80f8-827f-4fa7-a0af-c094a3917bea-ID')
        HdevPayment.set_api_key('HDEV-78fcb59b-f73a-481a-bf13-49aa6884f54b-KEY')
        response = HdevPayment.pay(phone_number, total_price, transaction_ref)
        if response.get('status') == 'success': 
            # Insert the order into the orders table
            cursor.execute('''INSERT INTO orders (user_id, product_id, quantity, total_price, delivery_address, phone_number, transaction_ref, status)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''', 
                        (session['user_id'], product_id, quantity, total_price, delivery_address, phone_number, transaction_ref, 'Pending'))
            
            # Reduce the quantity in the products table
            cursor.execute('''UPDATE products 
                            SET quantity = quantity - ? 
                            WHERE id = ?''', 
                        (quantity, product_id))
            
            conn.commit()
            
            # Clear session data after successful order
            session.pop('product_id', None)
            session.pop('quantity', None)
            session.pop('delivery_address', None)
            session.pop('phone_number', None)
            session.pop('adjusted_price', None)  # Clear adjusted price

            return redirect(url_for('order_wait', transaction_ref=transaction_ref))

        else:
            session['payment_error'] = response.get('message')
            return redirect(url_for('order_confirmation', product_id=product_id))

    phone_number = session.get('phone_number')  
    payment_error = session.get('payment_error')
    error_stor = None
    if payment_error:
        error_stor = payment_error
        session.pop('payment_error', None)
    else:
        error_stor = None
    return render_template('order_confirmation.html', 
                           product=product, 
                           quantity=session.get('quantity'), 
                           delivery_address=session.get('delivery_address'), 
                           phone_number=phone_number, 
                           error=error_stor, 
                           adjusted_price=adjusted_price)


@app.route('/order_wait/<transaction_ref>', methods=['GET'])
def order_wait(transaction_ref):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE transaction_ref = ?", (transaction_ref,))
    order = cursor.fetchone()
    conn.close()

    if order['status'] == 'Pending':
        HdevPayment.set_api_id('HDEV-77cf80f8-827f-4fa7-a0af-c094a3917bea-ID')
        HdevPayment.set_api_key('HDEV-78fcb59b-f73a-481a-bf13-49aa6884f54b-KEY')
        response = HdevPayment.get_pay(transaction_ref)
        if response.get('status') == 'success':
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE orders SET status = 'Success', transaction_id = ? WHERE transaction_ref = ?", (response.get('transaction_id'), transaction_ref))
            conn.commit()
            conn.close()
        elif response.get('status') == 'rejected':
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE orders SET status = 'Rejected' WHERE transaction_ref = ?", (transaction_ref,))
            conn.commit()
            conn.close()
        elif response.get('status') == 'failed':
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE orders SET status = 'Failed' WHERE transaction_ref = ?", (transaction_ref,))
            conn.commit()
            conn.close()
        elif response.get('status') == 'pending':
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE orders SET status = 'Pending' WHERE transaction_ref = ?", (transaction_ref,))
            conn.commit()
            conn.close()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE transaction_ref = ?", (transaction_ref,))
    order_ = cursor.fetchone()
    conn.close()

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (order_['product_id'],))
    product = cursor.fetchone()
    conn.close()
    if order_ is None:
        abort(404)
    return render_template('order_wait.html', order=order_, link_to_dashboard=url_for('orders'), current_link=url_for('order_wait', transaction_ref=transaction_ref), product=product)

@app.route('/product/<int:product_id>', methods=['GET'])
def product(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    product = cursor.fetchone()
    if product is None:
        abort(404)
    return render_template('view_product.html', product=product)
model = joblib.load('customer_trend_model.joblib')
location_encoder = joblib.load('location_encoder.joblib')
product_encoder = joblib.load('product_encoder.joblib')
trend_encoder = joblib.load('trend_encoder.joblib')
features = joblib.load('model_features.joblib')
locations = location_encoder.classes_.tolist()
products = product_encoder.classes_.tolist()


@app.route('/trending', methods=['GET'])
def get_trending_customers_and_products():
    user_id = session.get('user_id')
    if not user_id:
        flash("You need to log in first.", "error")
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()

    # Retrieve the cooperative_id associated with the logged-in user
    cursor.execute("SELECT role, id FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        flash("User not found.", "error")
        return redirect(url_for('login'))

    user_role = user['role']
    cooperative_id = user['id'] if user_role == 'cooperative' else None

    # Fetch the purchase data, filter by cooperative_id if the user is a cooperative
    if cooperative_id:
        cursor.execute(''' 
            SELECT * FROM clients_purchases 
            WHERE product_id IN ( 
                SELECT id FROM products WHERE cooperative_id = ? 
            ) 
        ''', (cooperative_id,))
    else:
        cursor.execute('SELECT * FROM clients_purchases')

    data = cursor.fetchall()
    columns = ['id', 'client_name', 'client_address', 'phone_number', 'product_id', 'product_name', 'quantity', 'amount', 'purchase_date']
    df = pd.DataFrame(data, columns=columns)
    df['purchase_date'] = pd.to_datetime(df['purchase_date'], format='%Y-%m-%d %H:%M:%S')

    # Calculate trends for clients and products
    client_trends = df.groupby('client_name')['amount'].sum().reset_index()
    client_trends = client_trends.sort_values(by='amount', ascending=False)

    product_trends = df.groupby('product_name')['quantity'].sum().reset_index()
    product_trends = product_trends.sort_values(by='quantity', ascending=False)

    # Get top 5 customers and top 3 products
    top_5_customers = client_trends.head(5).to_dict(orient='records')
    top_3_products = product_trends.head(3).to_dict(orient='records')

    # Calculate successful percentage and accuracy
    total_transactions = len(df)
    successful_transactions = len(df[df['amount'] > 0])  # Assuming successful transactions have a positive amount
    successful_percentage = (successful_transactions / total_transactions) * 100 if total_transactions > 0 else 0

    # Placeholder for accuracy (you can modify this as per your model's accuracy)
    accuracy = 98.5  # Example static value or calculated based on a model

    # Model used (if you have a model, you can replace this with the actual model name or type)
    model_used = "RandomForestClassifier"  # Example placeholder model

    conn.close()

    return render_template(
        'trend.html',
        top_5_customers=top_5_customers,
        top_3_products=top_3_products,
        successful_percentage=successful_percentage,
        accuracy=accuracy,
        model_used=model_used
    )


@app.route('/export_sales', methods=['GET'])
def export_sales():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
            SELECT product_name, client_name, client_address, phone_number, 
                   quantity, amount
            FROM clients_purchases
        """)
    sales = cursor.fetchall()
    output = StringIO()
    csv_writer = csv.writer(output)
    csv_writer.writerow(['Product', 'Address', 'Phone', 'Quantity', 'Revenue', 'Date'])
    for sale in sales:
        csv_writer.writerow([sale['product_name'], sale['client_address'], sale['phone_number'], sale['quantity'], sale['amount'], sale['purchase_date']])
    output.seek(0)
    return Response(output, mimetype='text/csv', headers={
        'Content-Disposition': 'attachment; filename=sales_report.csv'
    })

from sklearn.metrics import accuracy_score

@app.route('/train_and_predict', methods=['GET'])
def train_and_predict():
    import logging
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger("Train and Predict")
    
    try:
        # Retrieve user_id from session (assuming the user is logged in)
        user_id = session.get('user_id')
        if not user_id:
            flash("You need to log in first.", "error")
            return redirect(url_for('login'))

        conn = get_db_connection()

        # Retrieve the cooperative_id associated with the user (assuming the user is a cooperative)
        cursor = conn.cursor()
        cursor.execute("SELECT role, id FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()

        if not user:
            flash("User not found.", "error")
            return redirect(url_for('login'))

        user_role = user['role']
        cooperative_id = user['id'] if user_role == 'cooperative' else None

        # Fetch the products associated with the cooperative (if user is a cooperative)
        if cooperative_id:
            cursor.execute("SELECT id FROM products WHERE cooperative_id = ?", (cooperative_id,))
            product_ids = [row['id'] for row in cursor.fetchall()]

            # Fetch data from clients_purchases related to these product_ids
            query = """
                SELECT client_name, product_name, quantity, purchase_date 
                FROM clients_purchases 
                WHERE product_id IN ({})
            """.format(','.join('?' * len(product_ids)))
            data = pd.read_sql_query(query, conn, params=product_ids)
        else:
            # If the user is not a cooperative, fetch all the data
            query = "SELECT client_name, product_name, quantity, purchase_date FROM clients_purchases"
            data = pd.read_sql_query(query, conn)

        conn.close()

        if data.empty:
            return render_template('cooperative_dashboard.html', predicted_data=[])

        # Preprocessing and feature engineering
        data['purchase_date'] = pd.to_datetime(data['purchase_date'], errors='coerce')
        data.dropna(subset=['purchase_date'], inplace=True)  
        data['day_of_week'] = data['purchase_date'].dt.dayofweek
        data['month'] = data['purchase_date'].dt.month
        data['year'] = data['purchase_date'].dt.year
        data['is_weekend'] = data['day_of_week'].apply(lambda x: 1 if x >= 5 else 0)

        le_client = LabelEncoder()
        le_product = LabelEncoder()
        data['client_id'] = le_client.fit_transform(data['client_name'])
        data['product_id'] = le_product.fit_transform(data['product_name'])

        # Grouping data by client and product for aggregation
        grouped_data = data.groupby(['client_id', 'product_id']).agg({
            'quantity': 'sum',
            'day_of_week': 'mean',
            'is_weekend': 'mean'
        }).reset_index()

        grouped_data['target'] = grouped_data['quantity'].shift(-1).fillna(0)

        # Preparing features (X) and target (y)
        X = grouped_data.drop(columns=['target'])
        y = grouped_data['target']

        # Splitting the data for training and testing
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

        # Training the model
        model = RandomForestClassifier(random_state=42)
        model.fit(X_train, y_train)

        # Making predictions
        predictions = model.predict(X_test)

        # Calculate Accuracy
        accuracy = accuracy_score(y_test, predictions) * 100  # Convert to percentage

        # Calculate Successful Percentage (You can adjust this logic as needed)
        successful_predictions = sum(predictions == y_test)
        successful_percentage = (successful_predictions / len(y_test)) * 100

        # Prepare the predicted data for rendering
        predicted_data = pd.DataFrame({
            'client_id': X_test['client_id'],
            'product_id': X_test['product_id'],
            'predicted_quantity': predictions
        })
        predicted_data['client_name'] = le_client.inverse_transform(predicted_data['client_id'])
        predicted_data['product_name'] = le_product.inverse_transform(predicted_data['product_id'])

        # Converting to list of records
        predicted_data_list = predicted_data.to_dict(orient='records')

        # Pass the metrics to the template
        return render_template('future_order.html', 
                               predicted_data=predicted_data_list,
                               accuracy=accuracy,
                               successful_percentage=successful_percentage,
                               model_used="RandomForestClassifier")

    except Exception as e:
        logger.error(f"An error occurred: {e}", exc_info=True)
        return render_template('future_order.html', predicted_data=[], error_message=str(e))



@app.route('/submit_feedback', methods=['POST'])
def submit_feedback():
    data = request.form

    # Extract form data
    communication_preference = data.get('communication_preference')
    payment_preference = data.get('payment_preference')
    product_quality = data.get('product_quality')
    delivery_experience = data.get('delivery_experience')
    payment_process = data.get('payment_process')
    customer_support = data.get('customer_support')
    main_issue = data.get('main_issue')
    improvement_suggestion = data.get('improvement_suggestion')

    # Insert data into the database
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute('''
            INSERT INTO survey_responses (
                communication_preference, 
                payment_preference, 
                product_quality, 
                delivery_experience, 
                payment_process, 
                customer_support, 
                main_issue, 
                improvement_suggestion
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            communication_preference, 
            payment_preference, 
            product_quality, 
            delivery_experience, 
            payment_process, 
            customer_support, 
            main_issue, 
            improvement_suggestion
        ))

        conn.commit()

        # Flash success message and redirect to dashboard
        flash('Feedback submitted successfully!', 'success')
        return render_template('client_dashboard.html')

    except Exception as e:
        conn.rollback()

        # Flash error message
        flash(f'Error: {str(e)}', 'danger')
        return render_template('client_dashboard.html')

    finally:
        conn.close()

@app.route('/train_and_predict_survey', methods=['GET'])
def train_and_predict_survey():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Fetch survey responses
    cursor.execute('SELECT * FROM survey_responses')
    data = cursor.fetchall()
    conn.close()

    # Convert to DataFrame
    df = pd.DataFrame(data, columns=[
        'id', 'communication_preference', 'payment_preference',
        'product_quality', 'delivery_experience', 'payment_process',
        'customer_support', 'main_issue', 'improvement_suggestion', 'created_at'
    ])
    df = df.drop(columns=['id', 'created_at'])

    label_encoders = {col: LabelEncoder() for col in df.columns}
    for col in df.columns:
        df[col] = label_encoders[col].fit_transform(df[col])

    predictions = {}
    accuracies = {}
    successful_percentages = {}

    for target_column in df.columns:
        X = df.drop(columns=[target_column])
        y = df[target_column]

        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        model = RandomForestClassifier(random_state=42)
        model.fit(X_train, y_train)

        predicted_values = model.predict(X_test)
        decoded_predictions = label_encoders[target_column].inverse_transform(predicted_values)

        # Calculate accuracy
        accuracy = model.score(X_test, y_test) * 100
        accuracies[target_column] = accuracy

        # Calculate successful prediction percentage
        successful_predictions = (predicted_values == y_test).sum()
        successful_percentage = (successful_predictions / len(y_test)) * 100
        successful_percentages[target_column] = successful_percentage

        predictions[target_column] = decoded_predictions

    predicted_df = pd.DataFrame(predictions)

    # Get only the last record (last row)
    last_prediction = predicted_df.tail(1)

    # Calculate the overall accuracy and successful percentage for the survey
    overall_accuracy = sum(accuracies.values()) / len(accuracies)
    overall_successful_percentage = sum(successful_percentages.values()) / len(successful_percentages)

    return render_template('survey.html', 
                           predictions=last_prediction.to_dict(orient='records'),
                           accuracy=overall_accuracy,
                           successful_percentage=overall_successful_percentage,
                           model_used="RandomForestClassifier")


if __name__ == '__main__':
    app.run(debug=True, port=8080)

