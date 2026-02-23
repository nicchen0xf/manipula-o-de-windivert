import sys
from pynput import keyboard

def on_press(key):
    try:
        key_str = key.char if hasattr(key, 'char') else key.name if hasattr(key, 'name') else str(key)
        print(f'Key pressed: {key_str}')
        
        # Test the specific hotkeys used in the main app
        if key_str.lower() in ['f2', 'f3', 'f5']:
            print(f' Function key detected: {key_str}')
        elif key_str.lower() in ['f1', 'f4', 'f6', 'f7', 'f8', 'f9', 'f10', 'f11', 'f12']:
            print(f'  Other function key: {key_str}')
            
    except AttributeError:
        print(f'Special key pressed: {key}')

def on_release(key):
    try:
        key_str = key.char if hasattr(key, 'char') else key.name if hasattr(key, 'name') else str(key)
        print(f'Key released: {key_str}')
        
        if key_str == 'esc':
            print('Exiting...')
            return False
    except AttributeError:
        pass

print("Hotkey Test Script")
print("==================")
print("Press keys to test detection")
print("Press ESC to exit")
print()

# Start listening
with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
    listener.join() 