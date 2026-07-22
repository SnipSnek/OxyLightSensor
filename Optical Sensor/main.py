import pandas as pd
import matplotlib.pyplot as plt
import datetime
import pytz
import serial
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox

# --- Original ColorSensor Class ---
class ColorSensor:
    def __init__(self, sensor_number: str):
        self.sensor_number = str(sensor_number)
        self.df = self._create_empty_df()

    def _create_empty_df(self) -> pd.DataFrame:
        return pd.DataFrame(columns=["Red", "Green", "Blue"])

    def writeData(self, red: int, green: int, blue: int):
        new_row = pd.DataFrame(
            {"Red": [red], "Green": [green], "Blue": [blue]},
            index=[datetime.datetime.now(pytz.timezone('US/Eastern'))]
        )
        if self.df.empty:
            self.df = new_row
        else:
            self.df = pd.concat([self.df, new_row])

    def plotData(self):
        if self.df.empty:
            print(f"Sensor #{self.sensor_number} is empty. Nothing to plot.")
            return
        self.df.plot.line(
            xlabel="Time", ylabel="Color Saturation", 
            color=['red', 'green', 'blue'],
            title=f"Optical Sensor #{self.sensor_number}"
        )
        plt.show()

    def exportData(self, fileType: str):
        if self.df.empty:
            return
        timestamp = datetime.datetime.now(pytz.timezone("US/Eastern")).strftime("%Y-%m-%d_%H-%M-%S")
        filename = f"{timestamp} Optical Sensor Reading #{self.sensor_number}"
        
        match fileType.upper():  
            case "CSV":
                self.df.to_csv(f"{filename}.csv")
            case "EXCEL":
                self.df.to_excel(f"{filename}.xlsx")
            case _:
                print("File type not supported")

    def clearDataFrame(self):
        self.df = self._create_empty_df()

# --- GUI and Threading App ---
class SensorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Optical Sensor Data Logger")
        self.root.geometry("450x550")
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Configuration
        self.SERIAL_PORT = 'COM3'  # UPDATE THIS IF NEEDED
        self.BAUD_RATE = 9600
        
        # State variables
        self.sensors = {str(i): ColorSensor(i) for i in range(8)}
        self.is_recording = {str(i): False for i in range(8)}
        self.serial_connection = None
        self.is_listening = False
        
        self.build_ui()

    def build_ui(self):
        # Top Frame: Connection controls
        conn_frame = ttk.LabelFrame(self.root, text="Serial Connection", padding=10)
        conn_frame.pack(fill="x", padx=10, pady=5)

        self.btn_connect = ttk.Button(conn_frame, text="Connect to Arduino", command=self.start_serial)
        self.btn_connect.pack(side="left", padx=5)

        self.btn_disconnect = ttk.Button(conn_frame, text="Disconnect", command=self.stop_serial, state="disabled")
        self.btn_disconnect.pack(side="left", padx=5)

        self.status_label = ttk.Label(conn_frame, text="Status: Disconnected", foreground="red")
        self.status_label.pack(side="right", padx=5)

        # Middle Frame: Sensor Toggle Buttons
        sensor_frame = ttk.LabelFrame(self.root, text="Sensor Controls", padding=10)
        sensor_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.toggle_buttons = {}
        for i in range(7):
            if(i == 1 or i == 3):
                pass
            else:
                sensor_id = str(i)
                # Create a row for each sensor
                row = ttk.Frame(sensor_frame)
                row.pack(fill="x", pady=2)
                
                lbl = ttk.Label(row, text=f"Sensor {sensor_id}:", width=12)
                lbl.pack(side="left")
                
                # Start/Stop Recording Button
                btn_toggle = ttk.Button(
                    row, 
                    text="Start Recording", 
                    command=lambda sid=sensor_id: self.toggle_sensor(sid)
                )
                btn_toggle.pack(side="left", expand=True, fill="x", padx=(0, 5))
                self.toggle_buttons[sensor_id] = btn_toggle

                # Individual Export Button
                btn_export = ttk.Button(
                    row,
                    text="Export CSV",
                    command=lambda sid=sensor_id: self.export_single(sid),
                    width=12
                )
                btn_export.pack(side="right")

        # Bottom Frame: Export controls
        export_frame = ttk.LabelFrame(self.root, text="Data Management", padding=10)
        export_frame.pack(fill="x", padx=10, pady=5)

        ttk.Button(export_frame, text="Export All to CSV", command=self.export_all).pack(fill="x", pady=2)
        ttk.Button(export_frame, text="Clear All Data", command=self.clear_all).pack(fill="x", pady=2)

    # --- Button Commands ---

    def toggle_sensor(self, sensor_id):
        # Flip the boolean state
        current_state = self.is_recording[sensor_id]
        self.is_recording[sensor_id] = not current_state
        
        # Update button text and notify Arduino
        if self.is_recording[sensor_id]:
            self.toggle_buttons[sensor_id].config(text="Stop Recording")
            if self.serial_connection and self.serial_connection.is_open:
                self.serial_connection.write(f"ON,{sensor_id}\n".encode('utf-8'))
        else:
            self.toggle_buttons[sensor_id].config(text="Start Recording")
            if self.serial_connection and self.serial_connection.is_open:
                self.serial_connection.write(f"OFF,{sensor_id}\n".encode('utf-8'))

    def export_single(self, sensor_id):
        sensor = self.sensors[sensor_id]
        if not sensor.df.empty:
            sensor.exportData("CSV")
            messagebox.showinfo("Export Complete", f"Exported Sensor {sensor_id} data to CSV.")
        else:
            messagebox.showwarning("No Data", f"Sensor {sensor_id} has no data to export!")

    def export_all(self):
        count = 0
        for sensor in self.sensors.values():
            if not sensor.df.empty:
                sensor.exportData("CSV")
                count += 1
        
        if count > 0:
            messagebox.showinfo("Export Complete", f"Exported {count} sensor files as CSV.")
        else:
            messagebox.showwarning("No Data", "No data to export! All dataframes are empty.")

    def clear_all(self):
        if messagebox.askyesno("Confirm Clear", "Are you sure you want to clear all recorded data?"):
            for sensor in self.sensors.values():
                sensor.clearDataFrame()
            messagebox.showinfo("Cleared", "All dataframes have been cleared.")

    # --- Serial & Threading Logic ---

    def start_serial(self):
        try:
            self.serial_connection = serial.Serial(self.SERIAL_PORT, self.BAUD_RATE, timeout=1)
            time.sleep(2) # Give Arduino a moment to reset
            
            self.is_listening = True
            
            # Sync current UI states to the Arduino upon connecting
            for sid, is_rec in self.is_recording.items():
                if is_rec:
                    self.serial_connection.write(f"ON,{sid}\n".encode('utf-8'))

            # Start the background thread
            self.listener_thread = threading.Thread(target=self.read_serial_data, daemon=True)
            self.listener_thread.start()

            # Update UI
            self.status_label.config(text="Status: Connected", foreground="green")
            self.btn_connect.config(state="disabled")
            self.btn_disconnect.config(state="normal")
            
        except serial.SerialException as e:
            messagebox.showerror("Connection Error", f"Could not connect to {self.SERIAL_PORT}.\n\nDetails: {e}")

    def stop_serial(self):
        self.is_listening = False # This flag tells the thread to stop
        if self.serial_connection and self.serial_connection.is_open:
            # Tell Arduino to stop everything before closing
            for sid in self.is_recording.keys():
                self.serial_connection.write(f"OFF,{sid}\n".encode('utf-8'))
            time.sleep(0.1)
            self.serial_connection.close()
            
        # Update UI
        self.status_label.config(text="Status: Disconnected", foreground="red")
        self.btn_connect.config(state="normal")
        self.btn_disconnect.config(state="disabled")

    def read_serial_data(self):
        # This function runs continuously in the background thread
        while self.is_listening:
            if self.serial_connection.in_waiting > 0:
                try:
                    line = self.serial_connection.readline().decode('utf-8').strip()
                    parts = line.split(',')
                    
                    if len(parts) == 4:
                        sensor_id = parts[0]
                        r, g, b = int(parts[1]), int(parts[2]), int(parts[3])
                        
                        # Only save the data if the user has toggled recording ON
                        if sensor_id in self.is_recording and self.is_recording[sensor_id]:
                            self.sensors[sensor_id].writeData(r, g, b)
                            print(f"Recorded S{sensor_id}: R{r} G{g} B{b}")
                            
                except Exception as e:
                    # Ignore corrupted serial lines
                    pass

    def on_closing(self):
        # Cleanly shut down the serial port before closing the window
        self.stop_serial()
        self.root.destroy()

# --- Execution ---
if __name__ == "__main__":
    root = tk.Tk()
    app = SensorApp(root)
    root.mainloop()