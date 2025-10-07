import mysql.connector
from mysql.connector import errorcode
import hashlib
import getpass # To hide password input

# --- DATABASE CONFIGURATION ---
# Replace with your MySQL server details
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'Alokik@1603',
    'database': 'crypto_wallet'
}

# Display name used throughout the UI and messages. DB still stores 'PYC' as the asset_symbol.
DISPLAY_COIN_NAME = 'VishwaCoin'

def hash_password(password):
    """Hashes the password using SHA-256."""
    return hashlib.sha256(password.encode()).hexdigest()

def register_user(conn):
    """Registers a new user and creates a default wallet for them."""
    cursor = conn.cursor()
    username = input("Enter a new username: ")
    password = getpass.getpass("Enter a password: ")
    
    hashed_pass = hash_password(password)
    
    try:
        # Add user to the users table
        add_user_query = "INSERT INTO users (username, password_hash) VALUES (%s, %s)"
        cursor.execute(add_user_query, (username, hashed_pass))
        user_id = cursor.lastrowid # Get the new user's ID

        # Create a default wallet for the new user with 100 PYC (displayed as VishwaCoin)
        add_wallet_query = "INSERT INTO wallets (user_id, asset_symbol, balance) VALUES (%s, %s, %s)"
        cursor.execute(add_wallet_query, (user_id, 'PYC', 100.0))

        conn.commit()
        print(f"✅ User '{username}' registered successfully with a starting balance of 100 {DISPLAY_COIN_NAME}.")

    except mysql.connector.Error as err:
        if err.errno == errorcode.ER_DUP_ENTRY:
            print("❌ Error: This username is already taken.")
        else:
            print(f"❌ Error: {err}")
    finally:
        cursor.close()

def login_user(conn):
    """Logs in a user and returns their user_id if successful."""
    cursor = conn.cursor()
    username = input("Enter your username: ")
    password = getpass.getpass("Enter your password: ")
    
    hashed_pass = hash_password(password)
    
    query = "SELECT user_id FROM users WHERE username = %s AND password_hash = %s"
    cursor.execute(query, (username, hashed_pass))
    result = cursor.fetchone()
    cursor.close()
    
    if result:
        print(f"✅ Welcome, {username}!")
        return result[0] # Return user_id
    else:
        print("❌ Invalid username or password.")
        return None

def get_balance(conn, user_id, asset_symbol='PYC'):
    """Fetches and displays the user's balance."""
    cursor = conn.cursor()
    query = "SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s"
    cursor.execute(query, (user_id, asset_symbol))
    result = cursor.fetchone()
    cursor.close()
    
    if result:
        print(f"Your current balance: {result[0]} {DISPLAY_COIN_NAME}")
    else:
        print("❌ Could not retrieve balance.")

def transfer_crypto(conn, sender_id, asset_symbol='PYC'):
    """Transfers crypto from the logged-in user to another user using a transaction."""
    recipient_username = input("Enter the recipient's username: ")
    try:
        amount = float(input(f"Enter amount of {DISPLAY_COIN_NAME} to transfer: "))
        if amount <= 0:
            print("❌ Transfer amount must be positive.")
            return
    except ValueError:
        print("❌ Invalid amount.")
        return

    cursor = conn.cursor()
    
    try:
        # --- Start of Transaction ---
        conn.start_transaction()
        
        # 1. Get recipient ID
        cursor.execute("SELECT user_id FROM users WHERE username = %s", (recipient_username,))
        recipient = cursor.fetchone()
        if not recipient:
            raise ValueError("Recipient not found.")
        recipient_id = recipient[0]

        if sender_id == recipient_id:
            raise ValueError("You cannot send crypto to yourself.")

        # 2. Check sender's balance and lock the row for update
        cursor.execute("SELECT balance FROM wallets WHERE user_id = %s AND asset_symbol = %s FOR UPDATE", (sender_id, asset_symbol))
        sender_balance = cursor.fetchone()[0]

        if sender_balance < amount:
            raise ValueError("Insufficient funds.")

        # 3. Debit the sender
        new_sender_balance = sender_balance - amount
        cursor.execute("UPDATE wallets SET balance = %s WHERE user_id = %s AND asset_symbol = %s", (new_sender_balance, sender_id, asset_symbol))

        # 4. Credit the recipient
        cursor.execute("UPDATE wallets SET balance = balance + %s WHERE user_id = %s AND asset_symbol = %s", (amount, recipient_id, asset_symbol))

        # 5. Log the transaction
        cursor.execute(
            "INSERT INTO transactions (sender_id, recipient_id, asset_symbol, amount) VALUES (%s, %s, %s, %s)",
            (sender_id, recipient_id, asset_symbol, amount)
        )
        
        # If all steps are successful, commit the transaction
        conn.commit()
        print(f"✅ Successfully transferred {amount} {DISPLAY_COIN_NAME} to {recipient_username}.")

    except (ValueError, mysql.connector.Error) as err:
        # If any error occurs, roll back all changes
        print(f"❌ Transaction Failed: {err}")
        conn.rollback()

    finally:
        cursor.close()
        # --- End of Transaction ---

def main():
    """Main function to run the wallet application."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        print("🎉 Connected to MySQL Database!")
        
        logged_in_user_id = None
        
        while True:
            if not logged_in_user_id:
                print("\n--- Main Menu ---")
                print("1. Register")
                print("2. Login")
                print("3. Exit")
                choice = input("> ")
                if choice == '1':
                    register_user(conn)
                elif choice == '2':
                    logged_in_user_id = login_user(conn)
                elif choice == '3':
                    break
            else:
                print("\n--- Wallet Menu ---")
                print("1. Check Balance")
                print(f"2. Transfer {DISPLAY_COIN_NAME}")
                print("3. Logout")
                choice = input("> ")
                if choice == '1':
                    get_balance(conn, logged_in_user_id)
                elif choice == '2':
                    transfer_crypto(conn, logged_in_user_id)
                elif choice == '3':
                    logged_in_user_id = None
                    print("Logged out.")

    except mysql.connector.Error as err:
        if err.errno == errorcode.ER_ACCESS_DENIED_ERROR:
            print("❌ Something is wrong with your username or password")
        elif err.errno == errorcode.ER_BAD_DB_ERROR:
            print("❌ Database does not exist")
        else:
            print(err)
    finally:
        if 'conn' in locals() and conn.is_connected():
            conn.close()
            print("MySQL connection is closed.")

if __name__ == "__main__":
    main()
