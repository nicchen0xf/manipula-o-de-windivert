import os
import urllib.request
import zipfile
import shutil

def download_windivert():
    # WinDivert download URLs
    windivert_url = "https://github.com/basil00/Divert/releases/download/v1.4.3.4/WinDivert-1.4.3.4.zip"
    
    # Alternative URLs if the main one fails
    alternative_urls = [
        "https://github.com/basil00/Divert/releases/download/v1.4.3.4/WinDivert-1.4.3.4.zip",
        "https://github.com/basil00/Divert/releases/download/v1.4.3.3/WinDivert-1.4.3.3.zip",
        "https://github.com/basil00/Divert/releases/download/v1.4.3.2/WinDivert-1.4.3.2.zip"
    ]
    
    print("Downloading WinDivert files...")
    
    try:
        # Download the zip file
        print(f"Downloading from: {windivert_url}")
        urllib.request.urlretrieve(windivert_url, "WinDivert.zip")
        
        # Extract the zip file
        print("Extracting files...")
        with zipfile.ZipFile("WinDivert.zip", 'r') as zip_ref:
            zip_ref.extractall("WinDivert_temp")
        
        print("Copying required files...")
        dll_paths = [
            "WinDivert_temp/x64/WinDivert.dll",
            "WinDivert_temp/x86/WinDivert.dll", 
            "WinDivert_temp/WinDivert.dll"
        ]
        
        dll_found = False
        for dll_path in dll_paths:
            if os.path.exists(dll_path):
                shutil.copy2(dll_path, "WinDivert.dll")
                print(f"✓ Copied WinDivert.dll from {dll_path}")
                dll_found = True
                break
        
        sys_paths = [
            "WinDivert_temp/x64/WinDivert64.sys",
            "WinDivert_temp/x86/WinDivert64.sys",
            "WinDivert_temp/WinDivert64.sys"
        ]
        
        sys_found = False
        for sys_path in sys_paths:
            if os.path.exists(sys_path):
                shutil.copy2(sys_path, "WinDivert64.sys")
                print(f"✓ Copied WinDivert64.sys from {sys_path}")
                sys_found = True
                break
        shutil.rmtree("WinDivert_temp")
        os.remove("WinDivert.zip")
        
        if dll_found and sys_found:
            print("✓ WinDivert files downloaded and extracted successfully!")
            print("You can now run Fake_Lag.py")
        else:
            print("⚠ Some files may be missing. Please check manually.")
            
    except Exception as e:
        print(f"Error downloading WinDivert: {e}")
        print("\nManual download instructions:")
        print("1. Go to: https://github.com/basil00/Divert/releases")
        print("2. Download the latest WinDivert release")
        print("3. Extract and copy WinDivert.dll and WinDivert64.sys to this directory")

if __name__ == "__main__":
    download_windivert() 