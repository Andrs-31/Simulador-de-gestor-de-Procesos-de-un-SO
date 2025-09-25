import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum
import random

# Enum para los estados de los procesos
class ProcessState(Enum):
    NEW = "new"
    READY = "ready"
    RUNNING = "running"
    BLOCKED = "blocked"
    TERMINATED = "terminated"

    
@dataclass
# Clase que representa un proceso
class Process:
    id: int
    name: str
    app_name: str
    priority: int
    burst_time: int
    remaining_time: int
    arrival_time: int
    state: ProcessState
    color: str
    memory_usage: int # Nuevo campo para el uso de memoria en porcentaje
    terminated_at: Optional[int] = None
    blocked_start_time: Optional[int] = None # Para llevar el tiempo en que se bloqueó
    new_start_time: Optional[int] = None # Para llevar el tiempo en que fue creado
    ready_since: Optional[int] = None # <-- nuevo: tiempo en que entró en READY


# Clase que representa el gestor de procesos
class ProcessManager:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Simulador de Gestor de Procesos")
        self.root.geometry("1400x900")
        self.root.configure(bg='#0a0a0a')

        # Estado de la simulación
        self.is_running = False
        self.current_time = 0
        self.simulation_speed = 3  # Velocidad INICIAL
        self.next_process_id = 4
        self.last_user_running_id = None # Para round-robin
        self.blocked_cooldown = 0
        self.zombie_display_time = 5 # Tiempo en segundos que un proceso se queda en estado terminado
        self.time_quantum = 4 # Cuanto de tiempo para la interrupcion
        self.quantum_counter = 0 # Contador para el cuanto de tiempo actual

        # Mínimo tiempo que un proceso debe permanecer en READY antes de ser elegible para RUNNING
        self.min_ready_delay = 2 # puedes cambiarlo a 1, 2, etc.

        # Gestión de memoria ficticia
        self.total_ram = 100  # 100% de memoria disponible
        self.current_ram_usage = 0

        self.process_selector_combobox = None 
        self.selected_process_id = None

        # Procesos iniciales
        self.processes: List[Process] = []
        
        # Calcular uso de RAM inicial
        self.current_ram_usage = sum(p.memory_usage for p in self.processes if p.state != ProcessState.TERMINATED)

        # Variables de UI
        self.time_var = tk.StringVar(value="00:00")
        self.speed_var = tk.StringVar(value="3.0x")
        self.cpu_usage_var = tk.StringVar(value="0%")
        self.memory_usage_var = tk.StringVar(value="0%")

        self.setup_ui()
        self.update_display()

        # Hilo de simulación
        self.simulation_thread = None
        self.stop_simulation = False

    def setup_ui(self):
        # Estilo
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Title.TLabel', font=('Arial', 16, 'bold'), background='#0a0a0a', foreground='white')
        style.configure('Header.TLabel', font=('Arial', 12, 'bold'), background='#1a1a1a', foreground='white')
        style.configure('Info.TLabel', font=('Arial', 10), background='#1a1a1a', foreground='#888888')

        # Frame principal
        main_frame = tk.Frame(self.root, bg='#0a0a0a')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Header
        header_frame = tk.Frame(main_frame, bg='#1a1a1a', relief=tk.RAISED, bd=1)
        header_frame.pack(fill=tk.X, pady=(0, 10))

        title_label = ttk.Label(header_frame, text="Simulador de Gestor de Procesos", style='Title.TLabel')
        title_label.pack(side=tk.LEFT, padx=10, pady=10)

        # Controles de simulación
        controls_frame = tk.Frame(header_frame, bg='#1a1a1a')
        controls_frame.pack(side=tk.RIGHT, padx=10, pady=10)

        self.time_label = ttk.Label(controls_frame, textvariable=self.time_var, style='Info.TLabel')
        self.time_label.pack(side=tk.LEFT, padx=5)

        self.speed_label = ttk.Label(controls_frame, textvariable=self.speed_var, style='Info.TLabel')
        self.speed_label.pack(side=tk.LEFT, padx=5)

        self.start_button = tk.Button(
            controls_frame, text="Iniciar", command=self.toggle_simulation,
            bg='#22c55e', fg='white', font=('Arial', 10, 'bold')
        )
        self.start_button.pack(side=tk.LEFT, padx=5)

        reset_button = tk.Button(
            controls_frame, text="Reset", command=self.reset_simulation,
            bg='#ef4444', fg='white', font=('Arial', 10, 'bold')
        )
        reset_button.pack(side=tk.LEFT, padx=5)

        # Frame principal con 3 columnas
        content_frame = tk.Frame(main_frame, bg='#0a0a0a')
        content_frame.pack(fill=tk.BOTH, expand=True)

        # Columna izquierda - Lanzador de aplicaciones
        left_frame = tk.Frame(content_frame, bg='#1a1a1a', width=300)
        left_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 5))
        left_frame.pack_propagate(False)

        self.setup_app_launcher(left_frame)
        self.setup_speed_control(left_frame)
        self.setup_process_selector(left_frame)  # Se movió aquí
        self.setup_process_states(left_frame)    # Se movió aquí

        # Columna central - Diagrama y cola
        center_frame = tk.Frame(content_frame, bg='#1a1a1a')
        center_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        self.setup_process_diagram(center_frame)
        self.setup_process_queue(center_frame)

        # Columna derecha - Métricas
        right_frame = tk.Frame(content_frame, bg='#1a1a1a', width=300)
        right_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(5, 0))
        right_frame.pack_propagate(False)

        self.setup_system_metrics(right_frame)
        self.setup_console_panel(right_frame)

    def launch_application(self, app_name, display_name, burst_time, priority, color, memory): 
        new_process = Process(
            id=self.next_process_id,
            name=display_name,
            app_name=app_name,
            priority=priority,
            burst_time=burst_time,
            remaining_time=burst_time,
            arrival_time=self.current_time,
            state=ProcessState.NEW,
            color=color,
            memory_usage=memory,
            new_start_time=self.current_time # Marca el tiempo de creación
        )
        self.processes.append(new_process)
        self.next_process_id += 1
        self.log_to_console(f"Proceso '{display_name}' creado en estado NEW.")
        self.update_display()

    def setup_process_selector(self, parent):
        selector_frame = tk.LabelFrame(
            parent, text="Visualizar Proceso",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        selector_frame.pack(fill=tk.X, padx=10, pady=(0, 10))

        self.process_selector_combobox = ttk.Combobox(
            selector_frame, state="readonly", font=('Courier', 10)
        )
        self.process_selector_combobox.pack(fill=tk.X, padx=10, pady=10)
        self.process_selector_combobox.bind("<<ComboboxSelected>>", self.on_process_selected_combobox)

    def create_or_update_process_selector_combobox(self):
        values = [
            f"ID:{p.id} | {p.name} | {p.state.value}"
            for p in self.processes if p.state != ProcessState.TERMINATED
        ]

        if not values:
            # Si no hay procesos, mostrar un placeholder
            self.process_selector_combobox['values'] = ["(No hay procesos)"]
            self.process_selector_combobox.set("(No hay procesos)")
            self.selected_process_id = None
            return

        self.process_selector_combobox['values'] = values

        # Mantener selección si sigue existiendo
        if self.selected_process_id:
            proc = next((p for p in self.processes if p.id == self.selected_process_id), None)
            if proc:
                current_value = f"ID:{proc.id} | {proc.name} | {proc.state.value}"
                if current_value in values:
                    self.process_selector_combobox.set(current_value)
                    return
            self.selected_process_id = None
            self.process_selector_combobox.set('')
        else:
            self.process_selector_combobox.set('')

    def on_process_selected_combobox(self, event):
        idx = self.process_selector_combobox.current()
        if 0 <= idx < len(self.processes):
            process_info = self.process_selector_combobox.get()
            process_id = int(process_info.split('|')[0].strip().split(':')[1])
            self.selected_process_id = process_id
            self.update_display()
        else:
            self.selected_process_id = None
            self.update_display()

    def setup_app_launcher(self, parent):
        launcher_frame = tk.LabelFrame(
            parent, text="Lanzar Aplicaciones",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        launcher_frame.pack(fill=tk.X, padx=10, pady=10)

        apps = [
            ("Navegador", "Chrome", 12, 2, "#4285f4", 15),
            ("Editor", "VS Code", 20, 3, "#007acc", 20),
            ("Música", "Spotify", 8, 4, "#1db954", 5),
            ("Chat", "Discord", 6, 3, "#5865f2", 10),
            ("Juego", "Steam Game", 25, 5, "#1b2838", 40)
        ]

        for app_name, display_name, burst_time, priority, color, memory in apps:
            frame = tk.Frame(launcher_frame, bg='#1a1a1a')
            frame.pack(fill=tk.X, padx=5, pady=2)
            btn_launch = tk.Button(
                frame, text=f"🚀 {app_name} ({memory}%)",
                command=lambda a=app_name, d=display_name, b=burst_time, p=priority, c=color, m=memory:
                    self.launch_application(a, d, b, p, c, m),
                bg=color, fg='white', font=('Arial', 10, 'bold'),
                relief=tk.FLAT, pady=5
            )
            btn_launch.pack(side=tk.LEFT, fill=tk.X, expand=True)
            btn_terminate = tk.Button(
                frame, text="Terminar",
                command=lambda d=display_name: self.terminate_application(d),
                bg='#ef4444', fg='white', font=('Arial', 10, 'bold'),
                relief=tk.FLAT, padx=5
            )
            btn_terminate.pack(side=tk.RIGHT)

    def terminate_application(self, display_name):
        # Encontrar el proceso más reciente con ese nombre que no esté terminado
        processes_to_kill = [p for p in self.processes if p.name == display_name and p.state != ProcessState.TERMINATED]
        if not processes_to_kill:
            self.log_to_console(f"⚠️ No hay instancias de '{display_name}' para terminar.")
            return

        process_to_kill = processes_to_kill[-1] # Tomar la instancia más reciente

        if process_to_kill.state in [ProcessState.READY, ProcessState.BLOCKED]:
            self.log_to_console(f"💀 El proceso '{process_to_kill.name}' (ID:{process_to_kill.id}) ha sido terminado manualmente.")
            process_to_kill.state = ProcessState.TERMINATED
            process_to_kill.terminated_at = self.current_time
            # Limpiar timestamps relevantes
            process_to_kill.ready_since = None
            process_to_kill.blocked_start_time = None
            self.current_ram_usage -= process_to_kill.memory_usage
        else:
            self.log_to_console(f"⚠️ No se puede terminar el proceso '{process_to_kill.name}' (ID:{process_to_kill.id}) en estado {process_to_kill.state.name}.")
        
        self.update_display()

    def setup_speed_control(self, parent):
        speed_frame = tk.LabelFrame(
            parent, text="Control de Velocidad",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        speed_frame.pack(fill=tk.X, padx=10, pady=10)

        speeds = [0.25, 1.5, 2.0, 3.0, 6.0, 10.0]
        for speed in speeds:
            btn = tk.Button(
                speed_frame, text=f"{speed}x", 
                command=lambda s=speed: self.set_simulation_speed(s),
                bg='#374151', fg='white', font=('Arial', 9),
                relief=tk.FLAT, pady=2
            )
            btn.pack(side=tk.LEFT, padx=2, pady=5)

    def setup_process_states(self, parent):
        states_frame = tk.LabelFrame(
            parent, text="Estados Actuales",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        states_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.states_text = tk.Text(
            states_frame, bg='#0a0a0a', fg='white',
            font=('Courier', 9), height=15
        )
        states_scrollbar = tk.Scrollbar(states_frame, command=self.states_text.yview)
        self.states_text.config(yscrollcommand=states_scrollbar.set)

        self.states_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5) # <<-- CAMBIA ESTA LÍNEA
        states_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def setup_process_diagram(self, parent):
        diagram_frame = tk.LabelFrame(
            parent, text="Diagrama de Estados de Procesos",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        diagram_frame.pack(fill=tk.X, padx=10, pady=10)

        self.diagram_canvas = tk.Canvas(diagram_frame, bg='#0a0a0a', height=200)
        self.diagram_canvas.pack(fill=tk.X, padx=10, pady=10)

        self.draw_state_diagram()

    def setup_process_queue(self, parent):
        queue_frame = tk.LabelFrame(
            parent, text="Colas de Estados",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        queue_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.state_listboxes = {}
        state_names = [
            ("NEW", "🆕 Nuevo"),
            ("READY", "⏰ Listos"),
            ("RUNNING", "🖥️ Ejecución"),
            ("BLOCKED", "⏳ Bloqueado"),
            ("TERMINATED", "✅ Terminado")
        ]
        for state_key, state_label in state_names:
            frame = tk.Frame(queue_frame, bg='#1a1a1a')
            frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
            label = tk.Label(frame, text=state_label, bg='#1a1a1a', fg='white', font=('Arial', 11, 'bold'))
            label.pack()
            listbox = tk.Listbox(frame, bg='#0a0a0a', fg='white', font=('Courier', 9), selectmode=tk.NONE)
            listbox.pack(fill=tk.BOTH, expand=True)
            self.state_listboxes[state_key] = listbox

            if state_key == "RUNNING":
                self.cpu_process_label = tk.Label(
                    frame, text="CPU Inactiva",
                    bg='#1a1a1a', fg='#cccccc', font=('Arial', 5)
                )
                

    def setup_system_metrics(self, parent):
        metrics_frame = tk.LabelFrame(
            parent, text="Métricas del Sistema",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        metrics_frame.pack(fill=tk.X, padx=10, pady=10)

        cpu_frame = tk.Frame(metrics_frame, bg='#1a1a1a')
        cpu_frame.pack(fill=tk.X, padx=10, pady=5)

        tk.Label(cpu_frame, text="CPU:", bg='#1a1a1a', fg='white', font=('Arial', 10)).pack(side=tk.LEFT)
        self.cpu_label = tk.Label(
            cpu_frame, textvariable=self.cpu_usage_var,
            bg='#1a1a1a', fg='#22c55e', font=('Arial', 10, 'bold')
        )
        self.cpu_label.pack(side=tk.RIGHT)

        memory_frame = tk.Frame(metrics_frame, bg='#1a1a1a')
        memory_frame.pack(fill=tk.X, padx=10, pady=5)

        tk.Label(memory_frame, text="Memoria:", bg='#1a1a1a', fg='white', font=('Arial', 10)).pack(side=tk.LEFT)
        self.memory_label = tk.Label(
            memory_frame, textvariable=self.memory_usage_var,
            bg='#1a1a1a', fg='#3b82f6', font=('Arial', 10, 'bold')
        )
        self.memory_label.pack(side=tk.RIGHT)

        self.process_count_label = tk.Label(
            metrics_frame, text="Procesos: 0",
            bg='#1a1a1a', fg='white', font=('Arial', 10)
        )
        self.process_count_label.pack(fill=tk.X, padx=10, pady=5)

        self.message_label = tk.Label(
            parent, text="", bg='#1a1a1a', fg='#eab308',
            font=('Arial', 10), wraplength=280, justify=tk.LEFT
        )
        self.message_label.pack(fill=tk.X, padx=10, pady=10)

    def setup_console_panel(self, parent):
        console_frame = tk.LabelFrame(
            parent, text="Consola de Mensajes",
            bg='#1a1a1a', fg='white', font=('Arial', 12, 'bold')
        )
        console_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.console_text = tk.Text(
            console_frame, bg='#0a0a0a', fg='#eab308',
            font=('Consolas', 10), height=5, wrap=tk.WORD, state=tk.DISABLED
        )
        self.console_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    def draw_state_diagram(self, highlight_state=None):
        self.diagram_canvas.delete("all")
        states = {
            "NEW": (100, 100, "#3b82f6"),
            "READY": (250, 100, "#f109ac"),
            "RUNNING": (400, 100, "#22c55e"),
            "BLOCKED": (400, 50, "#f97316"),
            "TERMINATED": (550, 100, "#ef4444")
        }

        for state, (x, y, color) in states.items():
            outline = "white"
            width = 2
            if highlight_state and state == highlight_state:
                outline = "#facc15"
                width = 5
            self.diagram_canvas.create_oval(
                x-30, y-20, x+30, y+20, fill=color, outline=outline, width=width
            )
            self.diagram_canvas.create_text(x, y, text=state, fill="white", font=('Arial', 8, 'bold'))
            
        arrows = [
            (130, 100, 220, 100),  # NEW -> READY
            (280, 100, 370, 100),  # READY -> RUNNING
            (430, 100, 520, 100),  # RUNNING -> TERMINATED
            (400, 80, 400, 70),    # RUNNING -> BLOCKED
            (370, 50, 280, 80),    # BLOCKED -> READY
        ]

        for x1, y1, x2, y2 in arrows:
            self.diagram_canvas.create_line(x1, y1, x2, y2, fill="white", width=2, arrow=tk.LAST)

    def set_simulation_speed(self, speed):
        self.simulation_speed = speed
        self.speed_var.set(f"{speed}x")

    def toggle_simulation(self):
        if self.is_running:
            self.stop_simulation_thread()
        else:
            self.start_simulation_thread()

    def start_simulation_thread(self):
        self.is_running = True
        self.stop_simulation = False
        self.start_button.config(text="Pausar", bg='#ef4444')
        self.simulation_thread = threading.Thread(target=self.simulation_loop, daemon=True)
        self.simulation_thread.start()

    def stop_simulation_thread(self):
        self.is_running = False
        self.stop_simulation = True
        self.start_button.config(text="Iniciar", bg='#22c55e')

    def simulation_loop(self):
        while not self.stop_simulation:
            time.sleep(1.0 / self.simulation_speed)
            if not self.stop_simulation:
                self.current_time += 1
                self.process_scheduling()
                self.root.after(0, self.update_display)

    def process_scheduling(self):
        # Eliminar procesos terminados que ya cumplieron su tiempo de visibilidad
        finished_processes = [
            p for p in self.processes
            if p.state == ProcessState.TERMINATED and (self.current_time - p.terminated_at) >= self.zombie_display_time
        ]
        for p in finished_processes:
            self.processes.remove(p)
            # Ya no se loguea, se asume que desaparece

        # Transición automática de NEW a READY (con check de RAM)
        new_processes = [p for p in self.processes if p.state == ProcessState.NEW]
        if new_processes:
            # Ordena por prioridad para que los más importantes sean admitidos primero
            new_processes.sort(key=lambda p: p.priority)
            for p in new_processes:
                if (self.current_time - p.new_start_time) >= 1: # Un segundo de espera
                    if self.current_ram_usage + p.memory_usage <= self.total_ram:
                        p.state = ProcessState.READY
                        p.ready_since = self.current_time # <-- marcar tiempo en que entra en READY
                        self.current_ram_usage += p.memory_usage
                        # Mensaje reducido
                        self.log_to_console(f"Proceso '{p.name}' (ID:{p.id}) movido a READY.")
                    else:
                        # Mensaje reducido para no saturar
                        if self.current_time % 5 == 0: # Mostrar solo cada 5 segundos
                             self.log_to_console(f"⚠️ Proceso '{p.name}' esperando: RAM insuficiente.")

        # Procesos bloqueados
        for process in self.processes:
            if process.state == ProcessState.BLOCKED:
                if process.blocked_start_time and (self.current_time - process.blocked_start_time) >= random.randint(3, 7):
                    process.state = ProcessState.READY
                    process.blocked_start_time = None
                    process.ready_since = self.current_time # <-- marcar tiempo en que se desbloquea y entra en READY
                    self.log_to_console(f"Proceso '{process.name}' (ID:{process.id}) desbloqueado.")

        # Encuentra el proceso de usuario en ejecución (no sistema)
        running_user = next(
            (p for p in self.processes if p.state == ProcessState.RUNNING), None
        )

        if running_user:
            running_user.remaining_time -= 1
            self.quantum_counter += 1 # Incrementa el contador del quantum

            # Condición de interrupción por cuanto de tiempo
            if self.quantum_counter >= self.time_quantum:
                if running_user.remaining_time > 0:
                    running_user.state = ProcessState.READY
                    running_user.ready_since = self.current_time
                    self.last_user_running_id = None
                    self.log_to_console(f"⏰ '{running_user.name}' agotó cuanto, vuelve a READY.")
                self.quantum_counter = 0

            # Condición de terminación automática
            if running_user.remaining_time <= 0:
                running_user.state = ProcessState.TERMINATED
                running_user.terminated_at = self.current_time
                running_user.ready_since = None
                running_user.blocked_start_time = None
                self.current_ram_usage -= running_user.memory_usage
                self.last_user_running_id = None
                self.quantum_counter = 0 # Reiniciar contador
                self.log_to_console(f"✅ '{running_user.name}' ha terminado.")
                return
            
            # Condición de bloqueo aleatorio
            if random.random() < 0.1 and running_user.blocked_start_time is None:
                running_user.state = ProcessState.BLOCKED
                running_user.blocked_start_time = self.current_time
                running_user.ready_since = None
                self.quantum_counter = 0 # Reiniciar contador
                self.log_to_console(f"🔒 '{running_user.name}' se ha bloqueado.")
                return
            
            return

        # Si no hay proceso de usuario en RUNNING, selecciona el siguiente en READY (Round Robin FIFO)
        ready_users_eligible = [
            p for p in self.processes
            if p.state == ProcessState.READY
            and p.ready_since is not None and (self.current_time - p.ready_since) >= self.min_ready_delay
        ]

        if ready_users_eligible:
            # Ordenar por el tiempo en que entraron al estado READY (FIFO)
            ready_users_eligible.sort(key=lambda p: p.ready_since)
            next_process = ready_users_eligible[0] # El proceso con el 'ready_since' más bajo

            next_process.state = ProcessState.RUNNING
            next_process.ready_since = None # ya no está en READY
            self.last_user_running_id = next_process.id
            self.quantum_counter = 0 # Reinicia el contador de cuanto
            self.log_to_console(f"🖥️ '{next_process.name}' se está ejecutando.")
        else:
            pass # No hay procesos elegibles, la CPU está inactiva

    def reset_simulation(self):
        self.stop_simulation_thread()
        self.current_time = 0
        self.next_process_id = 1
        self.processes = []
        self.current_ram_usage = 0
        self.update_display()
        self.clear_console()
        self.quantum_counter = 0


    def update_display(self):
        minutes = self.current_time // 60
        seconds = self.current_time % 60
        self.time_var.set(f"{minutes:02d}:{seconds:02d}")

        self.states_text.config(state=tk.NORMAL)
        self.states_text.delete(1.0, tk.END)
        for process in self.processes:
            state_text = (
                f"ID:{process.id:2d} | "
                f"{process.name:<12} | "
                f"{process.state.value:<10} | "
                f"{process.remaining_time:3d}ms | "
                f"{process.memory_usage:3d}% RAM\n"
            )
            self.states_text.insert(tk.END, state_text)
        self.states_text.config(state=tk.DISABLED)
        
        selected_state = None
        if self.selected_process_id:
            proc = next((p for p in self.processes if p.id == self.selected_process_id), None)
            if proc:
                selected_state = proc.state.name
        self.draw_state_diagram(selected_state)

        running_process = next((p for p in self.processes if p.state == ProcessState.RUNNING), None)
        if running_process:
            cpu_text = (
                f"🟢 Ejecutando: {running_process.name} (ID:{running_process.id})\n"
                f"Progreso: {running_process.burst_time - running_process.remaining_time}/{running_process.burst_time}\n"
                f"Quantum restante: {self.time_quantum - self.quantum_counter}"
            )
            self.cpu_process_label.config(text=cpu_text, fg='#22c55e', font=('Arial', 13, 'bold'))
        else:
            self.cpu_process_label.config(text="CPU Inactiva", fg='#cccccc', font=('Arial', 11, 'bold'))

        for state_key in self.state_listboxes:
            self.state_listboxes[state_key].delete(0, tk.END)
            # Obtenemos y ordenamos la lista de procesos en READY
            processes_in_state = [p for p in self.processes if p.state.value == state_key.lower()]
            
            # ⬇️ CAMBIO CLAVE AQUÍ: Ordenar la lista de READY por el tiempo de llegada (`ready_since`)
            if state_key == "READY":
                processes_in_state.sort(key=lambda p: p.ready_since)

            for process in processes_in_state:
                if process.state == ProcessState.READY and process.ready_since is not None:
                    elapsed = self.current_time - process.ready_since
                    item_text = (
                        f"ID:{process.id:2d} | "
                        f"{process.name:<12} | "
                        f"P{process.priority} | "
                        f"READY:{elapsed:3d}s" # Tiempo en estado READY
                    )
                else:
                    item_text = (
                        f"ID:{process.id:2d} | "
                        f"{process.name:<12} | "
                        f"P{process.priority} | "
                        f"{process.remaining_time:3d}ms"
                    )
                self.state_listboxes[state_key].insert(tk.END, item_text)
        
        total_processes = len(self.processes)
        active_processes = len([p for p in self.processes if p.state != ProcessState.TERMINATED])

        cpu_usage = 100 if running_process else 0
        
        self.cpu_usage_var.set(f"{cpu_usage}%")
        self.memory_usage_var.set(f"{self.current_ram_usage}%")
        self.process_count_label.config(text=f"Procesos: {total_processes} | Activos: {active_processes}")

        self.create_or_update_process_selector_combobox()
        

    def log_to_console(self, message):
        self.console_text.config(state=tk.NORMAL)
        self.console_text.insert(tk.END, message + "\n")
        self.console_text.see(tk.END)
        self.console_text.config(state=tk.DISABLED)

    def clear_console(self, event=None):
        self.console_text.config(state=tk.NORMAL)
        self.console_text.delete(1.0, tk.END)
        self.console_text.config(state=tk.DISABLED)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = ProcessManager()
    app.run()