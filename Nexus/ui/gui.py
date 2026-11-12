import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import customtkinter as ctk
from tkinter import messagebox
from datetime import datetime, timedelta
import threading
import time
import queue
import asyncio

from core.post_core import executar_post
from core.config import save_env, load_env, ConfigError, REQUIRED_VARS, OPTIONAL_VARS
from core.agenda import (
    list_schedules,
    add_schedule,
    remove_schedule,
    parse_schedule_datetime,
    run_worker,
)

# 🔔 Notificação multiplataforma (Windows + Linux)
try:
    from desktop_notifier import DesktopNotifier
    notifier = DesktopNotifier(app_name="Nexus")
except Exception:
    notifier = None


# 🎨 Configuração global
ctk.set_appearance_mode("system")  # segue o SO
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Nexus | Ponto Digital")
        self.geometry("300x380")

        self.agendamento_ativo = False
        self._sending = False
        self.cancelar_event = threading.Event()

        # Fila thread → UI (toda interação com widgets acontece na main thread)
        self.ui_queue = queue.Queue()

        # Agenda (dia/horário): serializa envios e monitora agendamentos vencidos
        self._send_lock = threading.Lock()
        self._agenda_stop = threading.Event()
        threading.Thread(
            target=run_worker,
            args=(self._agenda_stop, self._fire_agenda),
            daemon=True,
        ).start()

        # ===== GRID =====
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)

        # ===== FRAME ESQUERDO =====
        self.left_frame = ctk.CTkFrame(self)
        self.left_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        # ===== FRAME DIREITO =====
        self.right_frame = ctk.CTkFrame(self, width=250)
        self.right_frame.grid(row=0, column=1, sticky="ns", padx=5, pady=10)

        # ===== CLOCK =====
        self.clock_label = ctk.CTkLabel(self.left_frame, text="", font=ctk.CTkFont(size=18))
        self.clock_label.pack(pady=10)

        # ===== STATUS =====
        self.status_label = ctk.CTkLabel(self.left_frame, text="Status: Idle")
        self.status_label.pack(pady=5)

        # ===== AÇÕES =====
        ctk.CTkLabel(self.left_frame, text="Ações", font=ctk.CTkFont(weight="bold")).pack(pady=5)

        self.btn_send = ctk.CTkButton(self.left_frame, text="Enviar Agora", command=self.enviar)
        self.btn_send.pack(pady=5)

        self.btn_schedule = ctk.CTkButton(self.left_frame, text="Agendar Envio", command=self.agendar)
        self.btn_schedule.pack(pady=5)

        self.btn_cancel = ctk.CTkButton(
            self.left_frame,
            text="Cancelar Agendamento",
            command=self.cancelar_agendamento,
            state="disabled"
        )
        self.btn_cancel.pack(pady=5)

        self.btn_agenda = ctk.CTkButton(self.left_frame, text="Agendar (dia/hora)",
                                        command=self.abrir_agenda)
        self.btn_agenda.pack(pady=5)

        # ===== CONFIG =====
        ctk.CTkLabel(self.left_frame, text="Configuração", font=ctk.CTkFont(weight="bold")).pack(pady=10)

        self.btn_config = ctk.CTkButton(self.left_frame, text="Configurar Variáveis",
                                       command=self.configurar_variaveis)
        self.btn_config.pack(pady=5)

        self.btn_help = ctk.CTkButton(self.left_frame, text="Mostrar Ajuda",
                                     command=self.toggle_help)
        self.btn_help.pack(pady=5)

        # ===== HELP =====
        self.help_visible = False
        self.right_frame.grid_remove()

        self.help_text = ctk.CTkLabel(
            self.right_frame,
            text=self.get_help_text(),
            justify="left",
            wraplength=220
        )
        self.help_text.pack(padx=10, pady=10)
        self.btn_help_close = ctk.CTkButton(self.right_frame, text="Ocultar Ajuda",
                                     command=self.close_help)
        self.btn_help_close.pack(pady=5)
        self.update_clock()
        self._poll_queue()

    # =========================
    # HELP
    # =========================
    def get_help_text(self):
        return (
            "📘 COMO USAR\n\n"
            "• Enviar Agora → Efetua o envio imediato\n"
            "• Agendar → Atraso envio em minutos\n"
            "• Agendar (dia/hora) → Cria agendamentos para dia e horário\n"
            "  determinados (é possível criar vários por dia)\n"
            "• Cancelar → Interrompe agendamento de envio\n"
            "• Configurar → Define credenciais\n\n"
            "Os dados são armazenados com criptografia na pasta raiz do usuário."
        )

    def toggle_help(self):
        if self.help_visible:
            self.right_frame.grid_remove()
        else:
            self.right_frame.grid()

        self.help_visible = not self.help_visible

    def close_help(self):
        if self.help_visible:
            self.right_frame.grid_remove()
            self.help_visible = False

    # =========================
    # CONFIG
    # =========================
    def configurar_variaveis(self):
        janela = ctk.CTkToplevel(self)

        # mantém na frente da janela principal
        janela.transient(self)
        janela.lift()
        janela.focus_force()

        # força prioridade temporária
        janela.attributes("-topmost", True)
        janela.after(100, lambda: janela.attributes("-topmost", False))

        janela.title("Configuração")
        janela.geometry("350x320")

        entries = {}
        try:
            env = load_env(interactive=False)
        except ConfigError:
            env = {}

        for var in REQUIRED_VARS + OPTIONAL_VARS:
            ctk.CTkLabel(
                janela,
                text=var
            ).pack(pady=2)

            entry = ctk.CTkEntry(
                janela,
                show="*" if "SENHA" in var else None
            )

            entry.insert(0, env.get(var, ""))
            entry.pack(pady=2)

            entries[var] = entry

        def salvar():
            data = {
                k: v.get()
                for k, v in entries.items()
            }

            # valida somente obrigatórios
            if not all(data.get(k) for k in REQUIRED_VARS):
                messagebox.showerror(
                    "Erro",
                    "Preencha os campos obrigatórios"
                )
                return

            save_env(data)

            messagebox.showinfo(
                "Sucesso",
                "Variáveis salvas"
            )

            janela.destroy()

        ctk.CTkButton(
            janela,
            text="Salvar",
            command=salvar
        ).pack(pady=10)

    # =========================
    # CLOCK
    # =========================
    def update_clock(self):
        now = datetime.now().strftime("%H:%M:%S")
        self.clock_label.configure(text=now)
        self.after(1000, self.update_clock)

    # =========================
    # FILA THREAD → UI
    # =========================
    def _poll_queue(self):
        try:
            while True:
                msg = self.ui_queue.get_nowait()
                self._handle_ui_message(msg)
        except queue.Empty:
            pass

        self.after(100, self._poll_queue)

    def _handle_ui_message(self, msg):
        kind = msg[0]

        if kind == "status":
            self._update_status(msg[1])

        elif kind == "buttons":
            self._set_running_state(msg[1])

        elif kind == "cancel_btn":
            self.btn_cancel.configure(state=msg[1])

        elif kind == "sending":
            self._sending = msg[1]

        elif kind == "agendamento":
            self.agendamento_ativo = msg[1]

        elif kind == "dialog":
            _, dlg_kind, title, text = msg
            if dlg_kind == "info":
                messagebox.showinfo(title, text)
            elif dlg_kind == "error":
                messagebox.showerror(title, text)
            elif dlg_kind == "warning":
                messagebox.showwarning(title, text)

        elif kind == "notify":
            self._notify(msg[1], msg[2])

        elif kind == "close_later":
            self.after(30000, self.destroy)

    # =========================
    # ENVIO
    # =========================
    def enviar(self):
        if self._sending:
            messagebox.showwarning("Atenção", "Já existe um envio em andamento.")
            return

        self._sending = True
        self._set_running_state(True)
        threading.Thread(target=self._do_send, daemon=True).start()

    def _do_send(self, show_dialog=True, auto_close=True):
        try:
            self.ui_queue.put(("status", "Enviando..."))

            sucesso, msg = executar_post(interactive=False)

        except ConfigError as e:
            self.ui_queue.put(("status", "Erro"))
            if show_dialog:
                self.ui_queue.put(("dialog", "error", "Erro", str(e)))

        except Exception as e:
            self.ui_queue.put(("status", "Erro"))
            if show_dialog:
                self.ui_queue.put(("dialog", "error", "Erro", f"Erro inesperado: {e}"))

        else:
            if sucesso:
                self.ui_queue.put(("status", "Sucesso"))
                if show_dialog:
                    self.ui_queue.put(("dialog", "info", "Sucesso", msg))
                self.ui_queue.put(("notify", "Sucesso", msg))
                if auto_close:
                    self.ui_queue.put(("close_later",))
            else:
                self.ui_queue.put(("status", "Erro"))
                if show_dialog:
                    self.ui_queue.put(("dialog", "error", "Erro", msg))
                self.ui_queue.put(("notify", "Erro", msg))

        finally:
            self.ui_queue.put(("sending", False))
            self.ui_queue.put(("buttons", False))

    # =========================
    # AGENDAMENTO
    # =========================
    def agendar(self):
        from tkinter import simpledialog

        if self.agendamento_ativo:
            messagebox.showwarning("Atenção", "Já existe agendamento.")
            return

        minutos = simpledialog.askinteger("Agendar", "Quantos minutos?")

        if minutos is None:
            return

        if minutos <= 0:
            messagebox.showerror("Erro", "Informe um número de minutos maior que zero.")
            return

        self.agendamento_ativo = True
        self.cancelar_event.clear()
        self.btn_cancel.configure(state="normal")

        threading.Thread(target=self._esperar_envio, args=(minutos,), daemon=True).start()

    def _esperar_envio(self, minutos):
        total = minutos * 60

        for i in range(total):
            if self.cancelar_event.is_set():
                self.ui_queue.put(("status", "Cancelado"))
                self.ui_queue.put(("agendamento", False))
                self.ui_queue.put(("cancel_btn", "disabled"))
                return

            restante = total - i
            self.ui_queue.put(("status", f"Agendado: {restante}s"))
            time.sleep(1)

        self.ui_queue.put(("agendamento", False))
        self.ui_queue.put(("cancel_btn", "disabled"))
        self._do_send()

    def cancelar_agendamento(self):
        if not self.agendamento_ativo:
            messagebox.showinfo("Info", "Sem agendamento.")
            return

        self.cancelar_event.set()
        self.btn_cancel.configure(state="disabled")
        self.agendamento_ativo = False

        self._update_status("Cancelado")
        messagebox.showinfo("Cancelado", "Agendamento cancelado.")

    # =========================
    # AGENDA (DIA/HORA)
    # =========================
    def _fire_agenda(self, sched):
        """Chamado pelo worker quando um agendamento vence: dispara o envio
        em segundo plano, sem diálogo e sem fechar a aplicação."""

        def _run():
            self._send_lock.acquire()
            try:
                self._do_send(show_dialog=False, auto_close=False)
            finally:
                self._send_lock.release()

        threading.Thread(target=_run, daemon=True).start()

    def abrir_agenda(self):
        janela = ctk.CTkToplevel(self)
        janela.transient(self)
        janela.lift()
        janela.focus_force()
        janela.attributes("-topmost", True)
        janela.after(100, lambda: janela.attributes("-topmost", False))

        janela.title("Agendamentos (dia/hora)")
        janela.geometry("420x460")

        ctk.CTkLabel(janela, text="Data (AAAA-MM-DD)").pack(pady=(12, 2))
        data_entry = ctk.CTkEntry(janela)
        data_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        data_entry.pack(padx=12, fill="x")

        ctk.CTkLabel(janela, text="Hora (HH:MM)").pack(pady=(8, 2))
        hora_entry = ctk.CTkEntry(janela)
        hora_entry.insert(0, "08:45")
        hora_entry.pack(padx=12, fill="x")

        list_frame = ctk.CTkScrollableFrame(janela, height=200)
        list_frame.pack(fill="both", expand=True, padx=12, pady=12)

        def _remove(sid):
            remove_schedule(sid)
            refresh()

        def refresh():
            for w in list_frame.winfo_children():
                w.destroy()

            scheds = list_schedules()
            if not scheds:
                ctk.CTkLabel(list_frame, text="Nenhum agendamento pendente.").pack(pady=10)
                return

            for s in scheds:
                row = ctk.CTkFrame(list_frame)
                row.pack(fill="x", pady=2)

                try:
                    label = datetime.fromisoformat(s["datetime"]).strftime("%d/%m/%Y %H:%M")
                except (ValueError, KeyError):
                    label = s.get("datetime", "?")

                ctk.CTkLabel(row, text=label).pack(side="left", padx=8)
                ctk.CTkButton(
                    row,
                    text="Remover",
                    width=70,
                    command=lambda sid=s["id"]: _remove(sid),
                ).pack(side="right", padx=8)

        def adicionar():
            data = data_entry.get().strip()
            hora = hora_entry.get().strip()

            try:
                dt = parse_schedule_datetime(data, hora)
            except ValueError as e:
                messagebox.showerror("Erro", str(e))
                return

            if dt <= datetime.now():
                messagebox.showerror("Erro", "O horário informado já passou.")
                return

            add_schedule(dt)
            messagebox.showinfo(
                "Agendado",
                f"Agendamento criado para {dt.strftime('%d/%m/%Y %H:%M')}.",
            )
            refresh()

        ctk.CTkButton(janela, text="Adicionar agendamento", command=adicionar).pack(pady=4)
        ctk.CTkButton(janela, text="Atualizar", command=refresh).pack(pady=(0, 12))

        refresh()

    # =========================
    # UTIL
    # =========================
    def _update_status(self, text):
        self.status_label.configure(text=f"Status: {text}")

    def _set_running_state(self, running):
        state = "disabled" if running else "normal"
        self.btn_send.configure(state=state)
        self.btn_schedule.configure(state=state)

    def _notify(self, title, msg):
        if notifier is None:
            return

        def _run():
            try:
                asyncio.run(notifier.send(title=title, message=msg, timeout=5))
            except Exception:
                pass

        threading.Thread(target=_run, daemon=True).start()


if __name__ == "__main__":
    app = App()
    app.mainloop()
