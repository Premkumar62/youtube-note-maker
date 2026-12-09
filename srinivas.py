import tkinter as tk
from tkinter import simpledialog, filedialog
from PIL import ImageGrab, Image, ImageTk
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas as pdf_canvas
import os


class CircuitEditor:
    def _init_(self, root):
        self.root = root
        self.root.title("Wire Frame Studio")
        self.root.geometry("1200x800")

        # Canvas for drawing circuit
        self.canvas = tk.Canvas(root, bg="#E6F7FF", width=900, height=800)
        self.canvas.grid(row=0, column=1, padx=10, pady=10)
        self.draw_grid()

        # Toolbox frame
        self.toolbox = tk.Frame(root, padx=10, pady=10, bg="#D9EAD3")
        self.toolbox.grid(row=0, column=0, sticky="ns")

        # Initialize toolbox and state variables
        self.init_toolbox()
        self.current_tool = None
        self.selected_item = None
        self.offset_x = 0
        self.offset_y = 0
        self.labels = {}
        self.history = []
        self.wire_start = None
        self.current_wire = None

        # Bind canvas events
        self.canvas.bind("<Button-1>", self.canvas_click)
        self.canvas.bind("<B1-Motion>", self.drag_component)
        self.canvas.bind("<ButtonRelease-1>", self.release_component)
        self.canvas.bind("<Button-3>", self.select_component)
        self.root.bind("<Control-z>", lambda e: self.undo())

    def draw_grid(self):
        """Draws grid on the canvas."""
        for i in range(0, 900, 20):
            self.canvas.create_line([(i, 0), (i, 800)], tag='grid_line', fill="#D3D3D3")
        for i in range(0, 800, 20):
            self.canvas.create_line([(0, i), (900, i)], tag='grid_line', fill="#D3D3D3")

    def init_toolbox(self):
        """Initializes toolbox with component buttons."""
        components = ["Resistor", "Capacitor", "Inductor", "DC Voltage Source",
                      "AC Voltage Source", "Ground", "Diode", "Ammeter",
                      "Voltmeter", "Wire"]
        tk.Label(self.toolbox, text="Components", font=("Arial", 14), bg="#D9EAD3").pack(pady=5)
        for component in components:
            tk.Button(self.toolbox, text=component, bg="#A4C8E1",
                      command=lambda c=component: self.set_tool(c)).pack(pady=2, padx=5)

        # Control Buttons
        tk.Button(self.toolbox, text="Clear Canvas", bg="#FFB3B3", command=self.clear_canvas).pack(pady=2, padx=5)
        tk.Button(self.toolbox, text="Undo", bg="#FFCC99", command=self.undo).pack(pady=2, padx=5)
        tk.Button(self.toolbox, text="Export as PNG", bg="#A4D65E", command=self.export_as_png).pack(pady=2, padx=5)
        tk.Button(self.toolbox, text="Export as PDF", bg="#A4D65E", command=self.export_as_pdf).pack(pady=2, padx=5)
        tk.Button(self.toolbox, text="Load Diagram", bg="#A4D65E", command=self.load_diagram).pack(pady=2, padx=5)

    def set_tool(self, tool):
        self.current_tool = tool

    def canvas_click(self, event):
        """Handles clicking on the canvas to place components or draw wires."""
        if self.current_tool:
            if self.current_tool.lower() == "wire":
                self.draw_wire(event)
            else:
                self.draw_component(event)

    def draw_wire(self, event):
        """Draws wire from start to end point, snapping to horizontal or vertical direction."""
        if self.wire_start is None:
            self.wire_start = (event.x, event.y)
            self.current_wire = self.canvas.create_line(event.x, event.y, event.x, event.y, fill="black", width=2)
        else:
            x_start, y_start = self.wire_start
            x_end, y_end = event.x, event.y

            dx = abs(x_end - x_start)
            dy = abs(y_end - y_start)

            if dx > dy:
                y_end = y_start
            else:
                x_end = x_start

            self.canvas.coords(self.current_wire, x_start, y_start, x_end, y_end)
            self.history.append(("create", self.current_wire))
            self.wire_start = None
            self.current_wire = None

    def draw_component(self, event):
        """Draws the appropriate symbol based on the selected tool"""
        value = simpledialog.askstring("Component Value", f"Enter value for {self.current_tool}:")
        if value is None:
            return

        if self.current_tool.lower() == "resistor":
            x1, y1, x2 = event.x, event.y, event.x + 60
            self.current_item = self.canvas.create_line(x1, y1, x1 + 10, y1 - 10,
                                                        x1 + 20, y1 + 10, x1 + 30, y1 - 10,
                                                        x1 + 40, y1 + 10, x1 + 50, y1 - 10,
                                                        x2, y1, fill="black", width=3)
            self.history.append(("create", self.current_item))
            self.add_label(event, "Resistor", value)
            self.create_terminals(event, x1, y1, x1 + 60, y1)
        elif self.current_tool.lower() == "capacitor":
            self.current_item = self.canvas.create_line(event.x, event.y, event.x + 10, event.y)
            self.canvas.create_line(event.x + 20, event.y, event.x + 30, event.y)
            self.canvas.create_line(event.x + 10, event.y - 10, event.x + 10, event.y + 10)
            self.canvas.create_line(event.x + 20, event.y - 10, event.x + 20, event.y + 10)
            self.history.append(("create", self.current_item))
            self.add_label(event, "Capacitor", value)
            self.create_terminals(event, event.x, event.y, event.x + 30, event.y)
        elif self.current_tool.lower() == "inductor":
            self.current_item = self.canvas.create_line(event.x, event.y, event.x + 10, event.y)
            self.canvas.create_arc(event.x + 10, event.y - 10, event.x + 30, event.y + 10, start=0, extent=180,
                                   style=tk.ARC)
            self.canvas.create_arc(event.x + 30, event.y - 10, event.x + 50, event.y + 10, start=0, extent=180,
                                   style=tk.ARC)
            self.current_item = self.canvas.create_line(event.x + 50, event.y, event.x + 60, event.y)
            self.history.append(("create", self.current_item))
            self.add_label(event, "Inductor", value)
            self.create_terminals(event, event.x, event.y, event.x + 60, event.y)
        elif self.current_tool.lower() == "dc voltage source":
            self.current_item = self.canvas.create_line(event.x, event.y, event.x + 10, event.y)
            self.canvas.create_line(event.x + 20, event.y, event.x + 30, event.y)
            self.canvas.create_line(event.x + 10, event.y - 20, event.x + 10, event.y + 20)
            self.canvas.create_line(event.x + 20, event.y - 10, event.x + 20, event.y + 10)
            self.history.append(("create", self.current_item))
            self.add_label(event, "dc voltage source", value)
            self.create_terminals(event, event.x, event.y, event.x + 30, event.y)
        elif self.current_tool.lower() == "ac voltage source":
            self.current_item = self.canvas.create_oval(event.x, event.y - 20, event.x + 40, event.y + 20, fill="white")
            self.canvas.create_line(event.x + 10, event.y, event.x + 30, event.y, fill="black", width=2)
            self.canvas.create_line(event.x + 20, event.y - 10, event.x + 20, event.y + 10, fill="black", width=2)
            self.history.append(("create", self.current_item))
            self.add_label(event, "AC Voltage Source", value)
            self.create_terminals(event, event.x, event.y, event.x + 40, event.y)
        elif self.current_tool.lower() == "ground":
            # Create the ground symbol
            self.current_item = self.canvas.create_line(event.x, event.y, event.x, event.y + 10)
            self.canvas.create_line(event.x - 10, event.y + 10, event.x + 10, event.y + 10)
            self.canvas.create_line(event.x - 5, event.y + 15, event.x + 5, event.y + 15)
            self.history.append(("create", self.current_item))
            self.create_terminals(event, event.x, event.y, event.x, event.y)

        elif self.current_tool.lower() == "diode":
            x1, y1 = event.x, event.y
            self.current_item = self.canvas.create_polygon(x1, y1 - 10, x1, y1 + 10, x1 + 20, y1, fill="black")
            self.canvas.create_line(event.x - 20, event.y, event.x + 20, event.y)
            self.canvas.create_line(event.x + 20, event.y - 10, event.x + 20, event.y + 10)
            self.history.append(("create", self.current_item))
            self.add_label(event, "Diode", value)
            self.create_terminals(event, x1 - 20, y1, x1 + 20, y1)
        elif self.current_tool.lower() == "ammeter":
            self.current_item = self.canvas.create_oval(event.x, event.y - 20, event.x + 40, event.y + 20, fill="white")
            self.canvas.create_text(event.x + 20, event.y, text="A", font=("Arial", 10, "bold"))
            self.history.append(("create", self.current_item))
            self.add_label(event, "Ammeter", value)
            self.create_terminals(event, event.x, event.y, event.x + 40, event.y)
        elif self.current_tool.lower() == "voltmeter":
            self.current_item = self.canvas.create_oval(event.x, event.y - 20, event.x + 40, event.y + 20, fill="white")
            self.canvas.create_text(event.x + 20, event.y, text="V", font=("Arial", 10, "bold"))
            self.history.append(("create", self.current_item))
            self.add_label(event, "Voltmeter", value)
            self.create_terminals(event, event.x, event.y, event.x + 40, event.y)

    def create_terminals(self, event, x_start, y_start, x_end, y_end):
        """Creates terminals at the endpoints of the components for connection purposes."""
        self.canvas.create_oval(x_start - 3, y_start - 3, x_start + 3, y_start + 3, fill="black")
        self.canvas.create_oval(x_end - 3, y_end - 3, x_end + 3, y_end + 3, fill="black")

    def add_label(self, event, component, value):
        """Adds a label for the component with its value."""
        label_id = self.canvas.create_text(event.x, event.y - 20, text=f"{component}: {value}", font=("Arial", 8))
        self.labels[self.current_item] = label_id

    def drag_component(self, event):
        """Drags the selected component across the canvas."""
        if self.selected_item:
            self.canvas.move(self.selected_item, event.x - self.offset_x, event.y - self.offset_y)
            self.offset_x = event.x
            self.offset_y = event.y

    def release_component(self, event):
        self.selected_item = None

    def select_component(self, event):
        """Selects a component to move."""
        self.selected_item = self.canvas.find_closest(event.x, event.y)[0]
        self.offset_x = event.x
        self.offset_y = event.y

    def clear_canvas(self):
        self.canvas.delete("all")
        self.labels.clear()
        self.history.clear()
        self.draw_grid()

    def undo(self):
        if self.history:
            action, item = self.history.pop()
            if action == "create":
                self.canvas.delete(item)
                if item in self.labels:
                    self.canvas.delete(self.labels[item])
                    del self.labels[item]

    def load_diagram(self):
        """Loads an existing diagram from a file."""
        file_path = filedialog.askopenfilename(filetypes=[("Image Files", ".png;.jpg;.jpeg;.gif")])
        if file_path:
            image = Image.open(file_path)
            self.display_image(image)

    def display_image(self, image):
        """Displays the loaded image on the canvas."""
        self.canvas.delete("all")  # Clear the canvas first
        self.draw_grid()  # Re-draw grid to maintain canvas design
        self.loaded_image = ImageTk.PhotoImage(image)  # Keep a reference to prevent garbage collection
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.loaded_image)

    def export_as_png(self):
        x = self.root.winfo_rootx() + self.canvas.winfo_x()
        y = self.root.winfo_rooty() + self.canvas.winfo_y()
        x1 = x + self.canvas.winfo_width()
        y1 = y + self.canvas.winfo_height()

        file_path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG files", "*.png")])
        if file_path:
            ImageGrab.grab().crop((x + 50, y, x1 + 400, y1)).save(file_path)

    def export_as_pdf(self):
        file_path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")])
        if file_path:
            pdf = pdf_canvas.Canvas(file_path, pagesize=letter)
            x = self.root.winfo_rootx() + self.canvas.winfo_x()
            y = self.root.winfo_rooty() + self.canvas.winfo_y()
            x1 = x + self.canvas.winfo_width()
            y1 = y + self.canvas.winfo_height()

            temp_file = "temp_screenshot.png"
            ImageGrab.grab().crop((x + 50, y, x1 + 4000, y1)).save(temp_file)
            pdf.drawImage(temp_file, 0, 0, width=letter[0], height=letter[1])
            pdf.save()
            os.remove(temp_file)


root = tk.Tk()
app = CircuitEditor(root)
root.mainloop()