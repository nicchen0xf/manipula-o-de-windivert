import sys
import time
import random
import threading
import os
import subprocess
import ctypes
from ctypes import *
from typing import Optional, Dict, List
from dataclasses import dataclass
import queue
from PyQt6.QtWidgets import (QApplication, QMainWindow, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QWidget, QLineEdit, QGroupBox, QFormLayout, QMessageBox)
from PyQt6.QtGui import QFont, QIcon, QKeySequence, QPainter, QColor, QPen, QBrush
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtCore import QSettings
from pynput import keyboard as pynput_keyboard
from pynput import mouse
from PyQt6.QtWidgets import QSystemTrayIcon, QMenu
from PyQt6.QtWidgets import QStyle

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception as e:
        print(f"Error checking admin privileges: {e}")
        return False

def ensure_admin():
    if not is_admin():
        try:
            if getattr(sys, 'frozen', False):
                script_path = sys.executable
                script_args = ""
            else:
                script_path = sys.executable
                script_args = f'"{" ".join(sys.argv)}"'
            ctypes.windll.shell32.ShellExecuteW(None, "runas", script_path, script_args, None, 1)
            sys.exit(0)
        except Exception as e:
            print(f"Failed during privilege elevation: {e}")
            print("The application requires administrative rights to function properly.")
            sys.exit(1)
    else:
        print("Running with administrative privileges.")

def hide_from_taskbar_and_capture(window):
    window.setWindowFlags(window.windowFlags() | Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
    if hasattr(ctypes, 'windll'):
        try:
            hwnd = window.winId()
            DWMWA_CLOAK = 13
            DWMWA_EXCLUDED_FROM_PEEK = 12
            user32 = ctypes.WinDLL('user32')
            dwmapi = ctypes.WinDLL('dwmapi')
            value = ctypes.c_int(1)
            dwmapi.DwmSetWindowAttribute(int(hwnd), DWMWA_CLOAK, ctypes.byref(value), ctypes.sizeof(value))
            dwmapi.DwmSetWindowAttribute(int(hwnd), DWMWA_EXCLUDED_FROM_PEEK, ctypes.byref(value), ctypes.sizeof(value))
            return True
        except Exception as e:
            print(f"Error hiding window from capture: {e}")
            return False
    return False

def toggle_visibility(window, show=True):
    if show:
        window.show()
        if window.isVisible():
            hide_from_taskbar_and_capture(window)
    else:
        window.hide()

class Direction:
    OUTBOUND = 0
    INBOUND = 1
    @staticmethod
    def from_int(value):
        if value == 0:
            return Direction.OUTBOUND
        elif value == 1:
            return Direction.INBOUND
        else:
            return Direction.INBOUND if value & 1 else Direction.OUTBOUND
    @staticmethod
    def to_string(direction):
        return "outbound" if direction == Direction.OUTBOUND else "inbound"

class WINDIVERT_ADDRESS(Structure):
    _fields_ = [("Direction", c_uint),("Timestamp", c_int64),("InterfaceIndex", c_uint32),("SubInterfaceIndex", c_uint32),("Data", c_byte * 8),]

@dataclass
class PacketInfo:
    data: bytearray
    length: int
    address: WINDIVERT_ADDRESS
    direction: int
    delay_ms: int

class WinDivertLib:
    def __init__(self, library_path: str = "WinDivert.dll"):
        try:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            search_paths = [os.path.join(script_dir, "WinDivert.dll"),os.path.join(script_dir, "WinDivert", "x64", "WinDivert.dll"),library_path,]
            dll_found = False
            for path in search_paths:
                if os.path.exists(path):
                    library_path = path
                    dll_found = True
                    break
            self.dll = windll.LoadLibrary(library_path)
            self._init_functions()
        except Exception as e:
            raise RuntimeError(f"Failed to load WinDivert library: {e}")
    def _init_functions(self):
        self.WinDivertOpen = self.dll.WinDivertOpen
        self.WinDivertOpen.restype = c_void_p
        self.WinDivertOpen.argtypes = [c_char_p, c_uint, c_int16, c_uint64]
        self.WinDivertClose = self.dll.WinDivertClose
        self.WinDivertClose.restype = c_bool
        self.WinDivertClose.argtypes = [c_void_p]
        self.WinDivertRecv = self.dll.WinDivertRecv
        self.WinDivertRecv.restype = c_bool
        self.WinDivertRecv.argtypes = [c_void_p, c_void_p, c_uint, POINTER(c_uint), POINTER(WINDIVERT_ADDRESS)]
        self.WinDivertSend = self.dll.WinDivertSend
        self.WinDivertSend.restype = c_bool
        self.WinDivertSend.argtypes = [c_void_p, c_void_p, c_uint, POINTER(WINDIVERT_ADDRESS), POINTER(c_uint)]

class ESPOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background:transparent;")
        self.mode_statuses = {"Teleport": False, "Fake Lag": False, "Ghost Hack": False}
        self.dragging = False
        self.drag_position = None
        self.setFixedWidth(400)
        self.init_ui()
        
    def init_ui(self):
        screen_geometry = QApplication.primaryScreen().geometry()
        height = 25
        width = 400
        self.setGeometry(screen_geometry.width() - width - 20, 20, width, height)
        
    def update_statuses(self, mode_states):
        self.mode_statuses = mode_states
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 180))
        painter.drawRoundedRect(0, 0, self.width(), self.height(), 5, 5)
        
        # Draw mode statuses
        font = QFont("Arial", 10, QFont.Weight.Bold)
        painter.setFont(font)
        section_width = self.width() / 3
        positions = {"Teleport": section_width / 2, "Fake Lag": section_width * 1.4, "Ghost Hack": section_width * 2.4}
        y_pos = self.height() // 2 + 5
        
        for mode, status in self.mode_statuses.items():
            text = f"{mode}: {'ON' if status else 'OFF'}"
            color = QColor(0, 255, 0) if status else QColor(255, 0, 0)
            text_width = painter.fontMetrics().horizontalAdvance(text)
            x_pos = positions[mode] - (text_width / 2)
            painter.setPen(color)
            painter.drawText(int(x_pos), y_pos, text)
            
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.drag_position = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            
    def mouseMoveEvent(self, event):
        if self.dragging and event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = self.mapToParent(event.position().toPoint() - self.drag_position)
            screen_geo = QApplication.primaryScreen().geometry()
            new_x = max(0, min(new_pos.x(), screen_geo.width() - self.width()))
            new_y = max(0, min(new_pos.y(), screen_geo.height() - self.height()))
            self.move(new_x, new_y)
            event.accept()
            
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            
    def enterEvent(self, event):
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        
    def leaveEvent(self, event):
        if not self.dragging:
            self.setCursor(Qt.CursorShape.ArrowCursor)

class DeveloperCreditOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background:transparent;")
        self.dragging = False
        self.drag_position = None
        self.setFixedSize(200, 20)
        self.init_ui()
        
    def init_ui(self):
        screen_geometry = QApplication.primaryScreen().geometry()
        width = 200
        height = 20
        x = screen_geometry.width() - width - 20
        y = screen_geometry.height() - height - 20
        self.setGeometry(x, y, width, height)
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        dev_font = QFont("Arial", 10, QFont.Weight.Normal)
        painter.setFont(dev_font)
        
        dev_text = "Developed by :"
        painter.setPen(QColor(0, 255, 0))  
        dev_text_width = painter.fontMetrics().horizontalAdvance(dev_text)
        dev_x = 0
        dev_y = self.height() - 5
        painter.drawText(dev_x, dev_y, dev_text)
        author_text = "bytenichen7"
        painter.setPen(QColor(255, 255, 255))  
        author_x = dev_x + dev_text_width + 2
        painter.drawText(author_x, dev_y, author_text)
        
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.drag_position = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            
    def mouseMoveEvent(self, event):
        if self.dragging and event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = self.mapToParent(event.position().toPoint() - self.drag_position)
            screen_geo = QApplication.primaryScreen().geometry()
            new_x = max(0, min(new_pos.x(), screen_geo.width() - self.width()))
            new_y = max(0, min(new_pos.y(), screen_geo.height() - self.height()))
            self.move(new_x, new_y)
            event.accept()
            
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            
    def enterEvent(self, event):
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        
    def leaveEvent(self, event):
        if not self.dragging:
            self.setCursor(Qt.CursorShape.ArrowCursor)

class FakeLag:
    def __init__(self, windivert_path: str = "WinDivert.dll"):
        self.windivert_path = windivert_path
        self.windivert = None
        self.handles = {}
        self.running_modes = set()
        self.stats = {"outbound": 0,"inbound": 0,"total_delay_ms": 0,"packets": 0}
    def initialize(self) -> bool:
        try:
            self.windivert = WinDivertLib(self.windivert_path)
            return True
        except Exception as e:
            print(f"Initialization failed: {e}")
            return False
    def start(self, mode: str, filter_string: str, delay_ms: int, jitter_ms: int) -> bool:
        try:
            if mode in self.running_modes:
                return True
            handle = self.windivert.WinDivertOpen(filter_string.encode(), 0, 0, 0)
            if not handle:
                print(f"Failed to open WinDivert handle for {mode}")
                return False
            self.handles[mode] = {"handle": handle,"config": {"delay_ms": delay_ms,"jitter_ms": jitter_ms,"filter": filter_string}}
            self.running_modes.add(mode)
            worker_thread = threading.Thread(target=self._packet_processing_loop, args=(mode,))
            worker_thread.daemon = True
            worker_thread.start()
            self.handles[mode]["thread"] = worker_thread
            return True
        except Exception as e:
            print(f"Failed to start {mode}: {e}")
            if mode in self.handles and self.handles[mode].get("handle"):
                self.windivert.WinDivertClose(self.handles[mode]["handle"])
                del self.handles[mode]
            return False
    def stop(self, mode: str = None):
        if mode is None:
            modes_to_stop = list(self.running_modes)
            for m in modes_to_stop:
                self._stop_mode(m)
        elif mode in self.running_modes:
            self._stop_mode(mode)
    def _stop_mode(self, mode: str):
        if mode not in self.running_modes:
            return
        self.running_modes.remove(mode)
        if mode in self.handles:
            handle_data = self.handles[mode]
            if "handle" in handle_data and handle_data["handle"]:
                self.windivert.WinDivertClose(handle_data["handle"])
            del self.handles[mode]
    def _packet_processing_loop(self, mode: str):
        if mode not in self.handles:
            return
        handle = self.handles[mode]["handle"]
        config = self.handles[mode]["config"]
        packet_buffer = create_string_buffer(65535)
        packet_len = c_uint(0)
        addr = WINDIVERT_ADDRESS()
        while mode in self.running_modes and handle:
            try:
                if not self.windivert.WinDivertRecv(handle, byref(packet_buffer), 65535, byref(packet_len), byref(addr)):
                    continue
                delay_ms = config["delay_ms"] + random.randint(-config["jitter_ms"], config["jitter_ms"])
                delay_ms = max(0, delay_ms)
                packet_data = bytearray(packet_buffer.raw[:packet_len.value])
                packet_direction = Direction.from_int(addr.Direction)
                self.stats["packets"] += 1
                self.stats["total_delay_ms"] += delay_ms
                if packet_direction == Direction.OUTBOUND:
                    self.stats["outbound"] += 1
                else:
                    self.stats["inbound"] += 1
                packet_info = PacketInfo(data=packet_data,length=packet_len.value,address=addr,direction=packet_direction,delay_ms=delay_ms)
                threading.Thread(target=self._delayed_send_packet,args=(mode, packet_info),daemon=True).start()
            except Exception as e:
                print(f"Error in processing loop for {mode}: {str(e)}")
                time.sleep(0.1)
    def _delayed_send_packet(self, mode: str, packet_info: PacketInfo):
        try:
            time.sleep(packet_info.delay_ms / 1000.0)
            if mode not in self.running_modes or mode not in self.handles:
                return
            handle = self.handles[mode]["handle"]
            buffer = create_string_buffer(bytes(packet_info.data), packet_info.length)
            length = c_uint(packet_info.length)
            self.windivert.WinDivertSend(handle, byref(buffer), length, byref(packet_info.address), None)
        except Exception:
            pass

def check_for_windivert(dll_path):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    search_paths = [os.path.join(script_dir, "WinDivert.dll"),os.path.join(script_dir, "WinDivert", "x64", "WinDivert.dll"),dll_path,]
    for path in search_paths:
        if os.path.exists(path):
            return True
    return False

class GhostHackGUI(QMainWindow):
    toggle_mode_signal = pyqtSignal(str)
    def __init__(self, windivert_path: str = "WinDivert.dll"):
        super().__init__()
        self.windivert_path = windivert_path
        self.dll_path = "WinDivert.dll"
        self.MODE_FILTERS = {"Ghost Hack": "(udp.DstPort>=10011 and udp.DstPort<=10020) and udp.PayloadLength>=50 && udp.PayloadLength<=300","Fake Lag": "(udp.SrcPort >= 10011 and udp.SrcPort <= 10019) and ip and ip.Protocol == 17 and ip.Length >= 52 and ip.Length <= 1491","Teleport": "(udp.DstPort>=10011 and udp.DstPort<=10020) and udp.PayloadLength>=45"}
        self.delay_ms = 100
        self.jitter_ms = 20
        self.port = 0
        self.mode_states = {mode: False for mode in self.MODE_FILTERS.keys()}
        self.mode_hotkeys = {"Ghost Hack": "f5","Fake Lag": "f3","Teleport": "f2"}
        self.fake_lag = FakeLag(self.dll_path)
        if not self.fake_lag.initialize():
            self.show_error("Failed to initialize WinDivert")
            sys.exit(1)
        self.settings = QSettings("GhostHack", "GhostHackSafe")
        self.load_settings()
        self.setup_hotkeys()
        self.esp_overlay = ESPOverlay(self)
        self.esp_overlay.show()
        
        self.dev_credit_overlay = DeveloperCreditOverlay(self)
        self.dev_credit_overlay.show()
            
        self.visible = True
        self.setup_system_tray()
        self.update_tray_icon()
        self.init_ui()

        
    def setup_system_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        self.tray_icon.setToolTip("NICHEN FAKE LAG")
        tray_menu = QMenu()
        self.visibility_action = tray_menu.addAction("Hide Application")
        self.visibility_action.triggered.connect(self.toggle_app_visibility)
        tray_menu.addSeparator()
        self.mode_actions = {}
        for mode in self.MODE_FILTERS.keys():
            action = tray_menu.addAction(f"Toggle {mode}")
            action.triggered.connect(lambda checked, m=mode: self.toggle_mode(m))
            self.mode_actions[mode] = action
        tray_menu.addSeparator()
        exit_action = tray_menu.addAction("Exit")
        exit_action.triggered.connect(lambda: sys.exit(0))
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.setVisible(True)
        self.tray_icon.activated.connect(self.tray_icon_activated)
        
    def tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggle_app_visibility()
            
    def update_tray_icon(self):
        if self.visible:
            self.visibility_action.setText("Hide Interface")
        for mode, action in self.mode_actions.items():
            is_active = mode in self.fake_lag.running_modes
            status_text = "ON" if is_active else "OFF"
            action.setText(f"{mode}: {status_text}")
            
    def toggle_app_visibility(self):
        self.visible = not self.visible
        toggle_visibility(self, self.visible)
        self.update_tray_icon()
        
    def init_ui(self):
        self.setWindowTitle("NICHEN - Fixed Hotkeys")
        self.setFixedSize(220, 190)
        main_layout = QVBoxLayout()
        
        self.status_label = QLabel("Status: All OFF")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setFont(QFont("Arial", 14))
        main_layout.addWidget(self.status_label)
        
        hotkey_group = QGroupBox("Hotkeys")
        hotkey_layout = QFormLayout()
        self.hotkey_inputs = {}
        
        for mode in self.MODE_FILTERS.keys():
            hk_input = QLineEdit(self.mode_hotkeys.get(mode, ""))
            hk_input.setReadOnly(True)
            # Fix: Use a proper method to handle mouse press events
            hk_input.mousePressEvent = lambda event, m=mode: self.start_hotkey_capture(event, m)
            hotkey_layout.addRow(f"{mode}:", hk_input)
            self.hotkey_inputs[mode] = hk_input
            
        hotkey_group.setLayout(hotkey_layout)
        main_layout.addWidget(hotkey_group)
        
        button_layout = QHBoxLayout()
        save_btn = QPushButton("Save Settings")
        save_btn.clicked.connect(self.save_settings)
        button_layout.addWidget(save_btn)
        
        reset_btn = QPushButton("Reset Hotkeys")
        reset_btn.clicked.connect(self.reset_hotkeys)
        button_layout.addWidget(reset_btn)
        
        main_layout.addLayout(button_layout)
        
        central_widget = QWidget()
        central_widget.setLayout(main_layout)
        self.setCentralWidget(central_widget)
        self.toggle_mode_signal.connect(self.toggle_mode)
        
    def reset_hotkeys(self):
        """Reset hotkeys to default values"""
        self.mode_hotkeys = {"Ghost Hack": "f5", "Fake Lag": "f3", "Teleport": "f2"}
        for mode, hotkey in self.mode_hotkeys.items():
            if mode in self.hotkey_inputs:
                self.hotkey_inputs[mode].setText(hotkey)
        self.setup_hotkeys()
        QMessageBox.information(self, "Reset", "Hotkeys reset to default values")
        
    def setup_hotkeys(self):
        try:
            if hasattr(self, '_keyboard_listener') and self._keyboard_listener:
                self._keyboard_listener.stop()
            if hasattr(self, '_mouse_listener') and self._mouse_listener:
                self._mouse_listener.stop()
                
            self._pressed_keys = set()
            
            def on_key_press(key):
                try:
                    key_str = key.char if hasattr(key, 'char') else key.name if hasattr(key, 'name') else str(key)
                    self._pressed_keys.add(key_str)
                    for mode, hotkey in self.mode_hotkeys.items():
                        if hotkey.lower() == key_str.lower():
                            print(f"Hotkey pressed: {hotkey} for {mode}")
                            self.toggle_mode_signal.emit(mode)
                except Exception as e:
                    print(f"Error in on_key_press: {e}")
                    
            def on_key_release(key):
                try:
                    key_str = key.char if hasattr(key, 'char') else key.name if hasattr(key, 'name') else str(key)
                    if key_str in self._pressed_keys:
                        self._pressed_keys.remove(key_str)
                except Exception as e:
                    print(f"Error in on_key_release: {e}")
                    
            def on_mouse_click(x, y, button, pressed):
                try:
                    button_name = str(button).replace('Button.', '')
                    mapped_name = {'middle': 'MButton','left': 'LButton','right': 'RButton','x1': 'XButton1','x2': 'XButton2'}.get(button_name, button_name)
                    if pressed:
                        self._pressed_keys.add(mapped_name)
                        for mode, hotkey in self.mode_hotkeys.items():
                            if hotkey.lower() == mapped_name.lower():
                                print(f"Mouse hotkey pressed: {hotkey} for {mode}")
                                self.toggle_mode_signal.emit(mode)
                    else:
                        if mapped_name in self._pressed_keys:
                            self._pressed_keys.remove(mapped_name)
                except Exception as e:
                    print(f"Error in on_mouse_click: {e}")
                    
            self._keyboard_listener = pynput_keyboard.Listener(on_press=on_key_press, on_release=on_key_release)
            self._mouse_listener = mouse.Listener(on_click=on_mouse_click)
            self._keyboard_listener.start()
            self._mouse_listener.start()
            
        except Exception as e:
            print(f"Error setting up hotkeys: {str(e)}")
            
    def start_hotkey_capture(self, event, mode):
        input_field = self.hotkey_inputs[mode]
        input_field.setText("Press a key...")
        input_field.setReadOnly(False)
        input_field.keyPressEvent = lambda e, m=mode: self.capture_hotkey(e, m)
        
    def start_mouse_capture(self, mode):
        input_field = self.hotkey_inputs[mode]
        def capture_mouse_press(event, field=input_field, m=mode):
            if event.button() == Qt.MouseButton.RightButton:
                field.setText('RButton')
            elif event.button() == Qt.MouseButton.MiddleButton:
                field.setText('MButton')
            elif event.button() == Qt.MouseButton.BackButton:
                field.setText('XButton1')
            elif event.button() == Qt.MouseButton.ForwardButton:
                field.setText('XButton2')
            self.mode_hotkeys[m] = field.text()
            self.setup_hotkeys()
            field.mousePressEvent = lambda event, m=m: self.start_hotkey_capture(event, m)
        input_field.mousePressEvent = capture_mouse_press
        
    def capture_hotkey(self, event, mode):
        input_field = self.hotkey_inputs[mode]
        if event.key() == Qt.Key.Key_Escape:
            input_field.setText(self.mode_hotkeys[mode])
        else:
            key_name = QKeySequence(event.key()).toString().lower()
            key_mapping = {'scrlk': 'ScrollLock'}
            key_name = key_mapping.get(key_name, key_name)
            input_field.setText(key_name)
            self.mode_hotkeys[mode] = key_name
            self.setup_hotkeys()
        input_field.setReadOnly(True)
        input_field.keyPressEvent = None
        self.start_mouse_capture(mode)
        
    def toggle_mode(self, mode):
        if not mode in self.MODE_FILTERS:
            return
        current_state = mode in self.fake_lag.running_modes
        if current_state:
            self.fake_lag.stop(mode)
            self.mode_states[mode] = False
            print(f"Stopped {mode}")
        else:
            filter_string = self.MODE_FILTERS[mode]
            success = self.fake_lag.start(mode, filter_string, self.delay_ms, self.jitter_ms)
            if success:
                self.mode_states[mode] = True
                print(f"Started {mode}")
            else:
                self.show_error(f"Failed to start {mode}")
        self.update_status_label()
        self.update_tray_icon()
        self.update_esp_overlay()
        
    def update_esp_overlay(self):
        current_states = {}
        for mode in self.MODE_FILTERS:
            current_states[mode] = (mode in self.fake_lag.running_modes)
        self.esp_overlay.update_statuses(current_states)
        
    def update_status_label(self):
        active_modes = [mode for mode in self.MODE_FILTERS if mode in self.fake_lag.running_modes]
        if not active_modes:
            self.status_label.setText("Status: All OFF")
        elif len(active_modes) == len(self.MODE_FILTERS):
            self.status_label.setText("Status: All ON")
        else:
            mode_text = ", ".join(active_modes)
            self.status_label.setText(f"Status: {mode_text}")
            
    def save_settings(self):
        for mode in self.MODE_FILTERS.keys():
            self.settings.setValue(f"hotkey_{mode}", self.mode_hotkeys[mode])
        QMessageBox.information(self, "Success", "Settings saved successfully")
        
    def load_settings(self):
        self.delay_ms = int(self.settings.value("delay_ms", 100))
        self.jitter_ms = int(self.settings.value("jitter_ms", 20))
        self.port = int(self.settings.value("port", 0))
        for mode in self.MODE_FILTERS.keys():
            state_value = self.settings.value(f"mode_state_{mode}", "false")
            self.mode_states[mode] = state_value.lower() == "true" if isinstance(state_value, str) else bool(state_value)
            default_key = "f5" if mode == "Ghost Hack" else "f3" if mode == "Fake Lag" else "f2"
            self.mode_hotkeys[mode] = self.settings.value(f"hotkey_{mode}", default_key)
            
    def show_error(self, message):
        print(f"Message: {message}")
        if "Failed" in message or "Error" in message or "Invalid" in message:
            QMessageBox.critical(self, "Error", message)
        elif "saved" in message:
            QMessageBox.information(self, "Success", message)
            
    def closeEvent(self, event):
        if hasattr(self, '_keyboard_listener') and self._keyboard_listener:
            self._keyboard_listener.stop()
        self.fake_lag.stop()
        if hasattr(self, 'esp_overlay'):
            self.esp_overlay.close()
        if hasattr(self, 'dev_credit_overlay'):
            self.dev_credit_overlay.close()
        if hasattr(self, 'tray_icon'):
            self.tray_icon.setVisible(False)
        event.accept()

def main():
    ensure_admin()
    app = QApplication(sys.argv)
    windivert_path = "WinDivert.dll"
    if not check_for_windivert(windivert_path):
        QMessageBox.critical(None, "Missing Library", "WinDivert library not found. Please place WinDivert.dll in the application directory.")
        sys.exit(1)
    window = GhostHackGUI(windivert_path)
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main() 