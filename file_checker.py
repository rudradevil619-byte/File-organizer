import os
import shutil

# Folder to organize
SOURCE_FOLDER = input("Enter folder path: ").strip()

# File extensions and their destination folders
FILE_TYPES = {
    "Images": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"],
    "Videos": [".mp4", ".mkv", ".avi", ".mov"],
    "Music": [".mp3", ".wav", ".aac"],
    "Documents": [".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx"],
    "Archives": [".zip", ".rar", ".7z"],
    "Programs": [".exe", ".msi"],
    "Python": [".py"],
}

# Check if folder exists
if not os.path.exists(SOURCE_FOLDER):
    print("Folder not found.")
    exit()

# Organize files
for file_name in os.listdir(SOURCE_FOLDER):

    file_path = os.path.join(SOURCE_FOLDER, file_name)

    # Ignore folders
    if not os.path.isfile(file_path):
        continue

    file_extension = os.path.splitext(file_name)[1].lower()

    moved = False

    # Find matching category
    for folder_name, extensions in FILE_TYPES.items():

        if file_extension in extensions:

            destination_folder = os.path.join(SOURCE_FOLDER, folder_name)

            # Create folder if it doesn't exist
            if not os.path.exists(destination_folder):
                os.mkdir(destination_folder)

            shutil.move(file_path, os.path.join(destination_folder, file_name))

            print(f"Moved: {file_name} -> {folder_name}")
            moved = True
            break

    # Unknown files
    if not moved:

        other_folder = os.path.join(SOURCE_FOLDER, "Others")

        if not os.path.exists(other_folder):
            os.mkdir(other_folder)

        shutil.move(file_path, os.path.join(other_folder, file_name))

        print(f"Moved: {file_name} -> Others")

print("\nOrganization completed!")