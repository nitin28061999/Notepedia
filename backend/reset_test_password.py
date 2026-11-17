
import getpass

from supabase import create_client


def main():
    supabase_url = input("Supabase project URL: ").strip()
    secret_key = getpass.getpass("Supabase secret key: ")
    user_id = input("Existing user's UUID: ").strip()

    new_password = getpass.getpass("New password: ")
    confirm_password = getpass.getpass("Confirm new password: ")

    if new_password != confirm_password:
        print("Passwords do not match.")
        return

    if len(new_password) < 8:
        print("Use a password with at least 8 characters.")
        return

    client = create_client(supabase_url, secret_key)

    response = client.auth.admin.update_user_by_id(
        user_id,
        {"password": new_password},
    )

    if response.user:
        print("Password updated successfully.")
        print("You can now sign in to Notepedia.")
    else:
        print("Password update could not be verified.")


if __name__ == "__main__":
    main()
