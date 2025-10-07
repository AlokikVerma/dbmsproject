from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import mysql.connector
from mysql.connector import errorcode
from main import DB_CONFIG, hash_password, DISPLAY_COIN_NAME
from datetime import timedelta, datetime
from decimal import Decimal, InvalidOperation
import json

app = Flask(__name__, static_folder='static', template_folder='templates')
# WARNING: replace for production
app.secret_key = 'dev-secret-change-me'
app.permanent_session_lifetime = timedelta(days=1)


def get_conn():
    return mysql.connector.connect(**DB_CONFIG)


@app.context_processor
def inject_coin_name():
    return dict(COIN_NAME=DISPLAY_COIN_NAME)


@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')


@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s", (user_id, 'PYC'))
        row = cursor.fetchone()
        balance = row[0] if row else Decimal('0')

        cursor.execute(
            "SELECT t.transaction_id, u1.username AS sender, u2.username AS recipient, t.asset_symbol, t.amount, t.transaction_time "
            "FROM transactions t "
            "LEFT JOIN users u1 ON u1.user_id = t.sender_id "
            "LEFT JOIN users u2 ON u2.user_id = t.recipient_id "
            "WHERE t.sender_id = %s OR t.recipient_id = %s "
            "ORDER BY t.transaction_time DESC LIMIT 10",
            (user_id, user_id)
        )
        transactions = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template('dashboard.html', balance=balance, transactions=transactions)


@app.route('/transactions')
def transactions():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT t.transaction_id, u1.username AS sender, u2.username AS recipient, t.asset_symbol, t.amount, t.transaction_time "
            "FROM transactions t "
            "LEFT JOIN users u1 ON u1.user_id = t.sender_id "
            "LEFT JOIN users u2 ON u2.user_id = t.recipient_id "
            "WHERE t.sender_id = %s OR t.recipient_id = %s "
            "ORDER BY t.transaction_time DESC",
            (user_id, user_id)
        )
        transactions = cursor.fetchall()

        # Calculate statistics
        total_sent = Decimal('0')
        total_received = Decimal('0')
        
        for t in transactions:
            if t[1] == session['username']:  # User is sender
                total_sent += t[4]
            else:  # User is recipient
                total_received += t[4]

    finally:
        cursor.close()
        conn.close()

    return render_template('transactions.html', transactions=transactions, total_sent=total_sent, total_received=total_received)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if not username or not password:
            flash('Please provide both username and password.', 'error')
            return redirect(url_for('register'))

        hashed = hash_password(password)

        conn = get_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)", (username, hashed))
            user_id = cursor.lastrowid
            cursor.execute("INSERT INTO wallets (user_id, asset_symbol, balance) VALUES (%s, %s, %s)", (user_id, 'PYC', Decimal('100.0')))
            conn.commit()
            flash(f"User '{username}' registered with 100 {DISPLAY_COIN_NAME}.", 'success')
            return redirect(url_for('login'))
        except mysql.connector.Error as err:
            if err.errno == errorcode.ER_DUP_ENTRY:
                flash('Username already taken.', 'error')
            else:
                flash(f'Database error: {err}', 'error')
            conn.rollback()
            return redirect(url_for('register'))
        finally:
            cursor.close()
            conn.close()

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        hashed = hash_password(password)

        conn = get_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT user_id FROM users WHERE username = %s AND password_hash = %s", (username, hashed))
            row = cursor.fetchone()
            if row:
                session.permanent = True
                session['user_id'] = row[0]
                session['username'] = username
                flash(f'Welcome, {username}!', 'success')
                return redirect(url_for('wallet'))
            else:
                flash('Invalid username or password.', 'error')
                return redirect(url_for('login'))
        finally:
            cursor.close()
            conn.close()

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/wallet')
def wallet():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s", (user_id, 'PYC'))
        row = cursor.fetchone()
        balance = row[0] if row else Decimal('0')

        cursor.execute(
            "SELECT t.transaction_id, u1.username AS sender, u2.username AS recipient, t.asset_symbol, t.amount, t.transaction_time "
            "FROM transactions t "
            "LEFT JOIN users u1 ON u1.user_id = t.sender_id "
            "LEFT JOIN users u2 ON u2.user_id = t.recipient_id "
            "WHERE t.sender_id = %s OR t.recipient_id = %s "
            "ORDER BY t.transaction_time DESC LIMIT 20",
            (user_id, user_id)
        )
        transactions = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template('wallet_overview.html', balance=balance, transactions=transactions)


@app.route('/wallet/transfer', methods=['GET'])
def wallet_transfer():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_id = session['user_id']
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s", (user_id, 'PYC'))
        row = cursor.fetchone()
        balance = row[0] if row else Decimal('0')
    finally:
        cursor.close()
        conn.close()
    
    return render_template('wallet_transfer.html', balance=balance)


@app.route('/wallet/receive')
def wallet_receive():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('wallet_receive.html')


@app.route('/transfer', methods=['POST'])
def transfer():
    if 'user_id' not in session:
        flash('Please login first.', 'error')
        return redirect(url_for('login'))

    sender_id = session['user_id']
    recipient_username = request.form.get('recipient', '').strip()
    try:
        amount = Decimal(request.form.get('amount', '0'))
    except (InvalidOperation, TypeError):
        flash('Invalid amount.', 'error')
        return redirect(url_for('wallet_transfer'))

    if amount <= Decimal('0'):
        flash('Amount must be positive.', 'error')
        return redirect(url_for('wallet_transfer'))

    conn = get_conn()
    cursor = conn.cursor()
    try:
        conn.start_transaction()

        cursor.execute("SELECT user_id FROM users WHERE username = %s", (recipient_username,))
        rec = cursor.fetchone()
        if not rec:
            raise ValueError('Recipient not found.')
        recipient_id = rec[0]

        if recipient_id == sender_id:
            raise ValueError('Cannot transfer to yourself.')

        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s FOR UPDATE", (sender_id, 'PYC'))
        sb_row = cursor.fetchone()
        if not sb_row:
            raise ValueError('Sender wallet not found.')
        sender_balance = sb_row[0]

        if sender_balance < amount:
            raise ValueError('Insufficient funds.')

        new_sender = sender_balance - amount
        cursor.execute("UPDATE wallets SET balance = %s WHERE user_id = %s AND asset_symbol = %s", (new_sender, sender_id, 'PYC'))
        cursor.execute("UPDATE wallets SET balance = balance + %s WHERE user_id = %s AND asset_symbol = %s", (amount, recipient_id, 'PYC'))

        cursor.execute("INSERT INTO transactions (sender_id, recipient_id, asset_symbol, amount) VALUES (%s, %s, %s, %s)", (sender_id, recipient_id, 'PYC', amount))

        conn.commit()

        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s", (sender_id, 'PYC'))
        updated = cursor.fetchone()
        remaining_balance = updated[0] if updated else Decimal('0')

        return render_template('transfer_result.html', amount=amount, recipient=recipient_username, balance=remaining_balance)
    except (ValueError, mysql.connector.Error) as err:
        conn.rollback()
        flash(f'Transfer failed: {err}', 'error')
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for('wallet_transfer'))


@app.route('/api/dashboard-data')
def api_dashboard_data():
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401

    user_id = session['user_id']
    conn = get_conn()
    cursor = conn.cursor()
    try:
        # Get balance
        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s", (user_id, 'PYC'))
        row = cursor.fetchone()
        balance = float(row[0]) if row else 0.0

        # Get recent transactions for chart
        cursor.execute(
            "SELECT DATE(t.transaction_time) as date, COUNT(*) as count "
            "FROM transactions t "
            "WHERE (t.sender_id = %s OR t.recipient_id = %s) "
            "AND t.transaction_time >= DATE_SUB(NOW(), INTERVAL 30 DAY) "
            "GROUP BY DATE(t.transaction_time) "
            "ORDER BY date DESC",
            (user_id, user_id)
        )
        transaction_data = cursor.fetchall()

        # Format transaction data for chart
        transactions = []
        for row in transaction_data:
            transactions.append({
                'date': row[0].strftime('%Y-%m-%d'),
                'count': row[1]
            })

        # Portfolio data (mock for now)
        portfolio = [
            {'name': 'VishwaCoin', 'value': balance * 50000, 'change': 2.1},
            {'name': 'Ethereum', 'value': 4200, 'change': 1.8},
            {'name': 'Bitcoin', 'value': 850, 'change': -0.5}
        ]

        return jsonify({
            'balance': balance,
            'transactions': transactions,
            'portfolio': portfolio,
            'timestamp': datetime.now().isoformat()
        })

    finally:
        cursor.close()
        conn.close()


@app.route('/api/price-data')
def api_price_data():
    # Mock price data - in production, this would fetch from a real API
    import random
    import time
    
    base_price = 50000
    variation = random.uniform(-1000, 1000)
    current_price = base_price + variation
    
    return jsonify({
        'price': current_price,
        'change': variation,
        'change_percent': (variation / base_price) * 100,
        'timestamp': datetime.now().isoformat()
    })


@app.route('/settings')
def settings():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    return render_template('settings.html')


@app.route('/help')
def help():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    return render_template('help.html')


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
