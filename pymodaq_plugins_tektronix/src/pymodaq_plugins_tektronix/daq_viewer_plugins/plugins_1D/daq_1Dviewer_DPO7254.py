"""
PyMoDAQ 5.1 plugin for the Tektronix DPO7254 oscilloscope (via PyVISA / TCPIP).

Filename  : daq_1Dviewer_DPO7254.py
Class     : DAQ_1DViewer_DPO7254
Dimension : 1D  (one waveform per active channel per acquisition)

Parameters exposed in the UI
────────────────────────────
• Connection group
    - visa_address   : VISA resource string  (default TCPIP::192.168.1.100::INSTR)
• Channels group   (one bool_push per channel)
    - ch1_enabled … ch4_enabled
• Timebase group
    - time_per_div   : horizontal scale in seconds/div  (float, 1 ns … 10 s)
• Vertical group   (one float per channel)
    - ch1_scale … ch4_scale : V/div
"""

import numpy as np
import pyvisa

from pymodaq.utils.data import Axis, DataFromPlugins, DataToExport
from pymodaq.control_modules.viewer_utility_classes import DAQ_Viewer_base, comon_parameters
from pymodaq.utils.parameter import utils as putils
from pymodaq.utils.logger import set_logger, get_module_name
from pymodaq.utils.daq_utils import ThreadCommand

logger = set_logger(get_module_name(__file__))

# ── channel list ──────────────────────────────────────────────────────────────
CHANNELS = ["CH1", "CH2", "CH3", "CH4"]


class DAQ_1DViewer_DPO7254(DAQ_Viewer_base):
    """
    PyMoDAQ 1D-viewer plugin for the Tektronix DPO7254 oscilloscope.

    Each enabled channel produces one DataFromPlugins 1D trace.
    The x-axis is shared and expressed in seconds.
    """

    # ── class-level metadata ──────────────────────────────────────────────────
    hardware_averaging = False
    live_mode_available = True

    # ── UI parameters ─────────────────────────────────────────────────────────
    params = comon_parameters + [

        # ── Connection ────────────────────────────────────────────────────────
        {
            "title": "Connection",
            "name": "connection",
            "type": "group",
            "children": [
                {
                    "title": "VISA address:",
                    "name": "visa_address",
                    "type": "str",
                    "value": "TCPIP::192.168.1.100::INSTR",
                },
                {
                    "title": "Timeout (ms):",
                    "name": "timeout_ms",
                    "type": "int",
                    "value": 10000,
                    "min": 1000,
                },
                {
                    "title": "IDN:",
                    "name": "idn",
                    "type": "str",
                    "value": "",
                    "readonly": True,
                },
            ],
        },

        # ── Channel enable / disable ──────────────────────────────────────────
        {
            "title": "Channels",
            "name": "channels",
            "type": "group",
            "children": [
                {
                    "title": "CH1",
                    "name": "ch1_enabled",
                    "type": "bool_push",
                    "value": True,
                    "label": "CH1",
                },
                {
                    "title": "CH2",
                    "name": "ch2_enabled",
                    "type": "bool_push",
                    "value": True,
                    "label": "CH2",
                },
                {
                    "title": "CH3",
                    "name": "ch3_enabled",
                    "type": "bool_push",
                    "value": True,
                    "label": "CH3",
                },
                {
                    "title": "CH4",
                    "name": "ch4_enabled",
                    "type": "bool_push",
                    "value": True,
                    "label": "CH4",
                },
            ],
        },

        # ── Timebase ──────────────────────────────────────────────────────────
        {
            "title": "Timebase",
            "name": "timebase",
            "type": "group",
            "children": [
                {
                    "title": "Time / div (s):",
                    "name": "time_per_div",
                    "type": "float",
                    "value": 20e-9,
                    "min": 1e-9,
                    "max": 10.0,
                    "siPrefix": True,
                    "suffix": "s",
                },
            ],
        },

        # ── Vertical (V/div per channel) ──────────────────────────────────────
        {
            "title": "Vertical",
            "name": "vertical",
            "type": "group",
            "children": [
                {
                    "title": "CH1 V/div:",
                    "name": "ch1_scale",
                    "type": "float",
                    "value": 0.7,
                    "min": 1e-3,
                    "max": 100.0,
                    "siPrefix": True,
                    "suffix": "V",
                },
                {
                    "title": "CH2 V/div:",
                    "name": "ch2_scale",
                    "type": "float",
                    "value": 0.7,
                    "min": 1e-3,
                    "max": 100.0,
                    "siPrefix": True,
                    "suffix": "V",
                },
                {
                    "title": "CH3 V/div:",
                    "name": "ch3_scale",
                    "type": "float",
                    "value": 0.7,
                    "min": 1e-3,
                    "max": 100.0,
                    "siPrefix": True,
                    "suffix": "V",
                },
                {
                    "title": "CH4 V/div:",
                    "name": "ch4_scale",
                    "type": "float",
                    "value": 0.7,
                    "min": 1e-3,
                    "max": 100.0,
                    "siPrefix": True,
                    "suffix": "V",
                },
            ],
        },
    ]

    # ── helpers ───────────────────────────────────────────────────────────────

    @property
    def _active_channels(self):
        """Return list of channel names (e.g. ['CH1', 'CH3']) that are enabled."""
        mapping = {
            "CH1": "ch1_enabled",
            "CH2": "ch2_enabled",
            "CH3": "ch3_enabled",
            "CH4": "ch4_enabled",
        }
        return [ch for ch in CHANNELS
                if self.settings.child("channels", mapping[ch]).value()]

    def _ch_scale_name(self, ch: str) -> str:
        """Return the settings child name for a channel's V/div."""
        return ch.lower() + "_scale"

    # ── scope helpers ─────────────────────────────────────────────────────────

    def _configure_scope(self):
        """
        Push all current settings to the scope:
          - channel visibility
          - V/div per channel
          - timebase
          - max record length
          - binary transfer format
        """
        scope = self.controller

        scope.write("*CLS")
        scope.write("ACQUIRE:STATE STOP")

        # Channel selection & vertical scale
        for ch in CHANNELS:
            enabled = ch in self._active_channels
            scope.write(f"SELECT:{ch} {'ON' if enabled else 'OFF'}")
            if enabled:
                scale_name = self._ch_scale_name(ch)
                scale = self.settings.child("vertical", scale_name).value()
                scope.write(f"{ch}:SCALE {scale:.6e}")
                scope.write(f"{ch}:POSITION 0")

        # Timebase
        t_per_div = self.settings.child("timebase", "time_per_div").value()
        scope.write(f"HOR:MAIN:SCALE {t_per_div:.6e}")

        # Maximum record length
        scope.write("ACQUIRE:MODE SAMPLE")
        try:
            scope.write("HOR:RECORDLENGTH MAX")
        except Exception:
            pass  # not all firmware versions support this literal

        # Binary transfer format
        scope.write("DATA:ENC RPB")
        scope.write("DATA:WIDTH 1")

        scope.write("ACQUIRE:STATE RUN")
        scope.query("*OPC?")

    def _read_waveform(self, ch: str):
        """
        Transfer one channel's waveform from the scope.

        Returns
        -------
        time     : np.ndarray  (seconds)
        voltage  : np.ndarray  (volts)
        """
        scope = self.controller
        scope.write(f"DATA:SOURCE {ch}")

        xinc  = float(scope.query("WFMPRE:XINCR?"))
        xzero = float(scope.query("WFMPRE:XZERO?"))
        ymult = float(scope.query("WFMPRE:YMULT?"))
        yzero = float(scope.query("WFMPRE:YZERO?"))
        yoff  = float(scope.query("WFMPRE:YOFF?"))

        raw = scope.query_binary_values(
            "CURV?",
            datatype="B",
            container=np.array,
        )
        voltage = (raw.astype(np.float64) - yoff) * ymult + yzero
        time    = np.arange(len(voltage)) * xinc + xzero
        return time, voltage

    # ── mandatory PyMoDAQ methods ─────────────────────────────────────────────

    def ini_detector(self, controller=None):
        """
        Initialise the oscilloscope.

        PyMoDAQ calls this once when the user clicks "Initialise".
        `controller` is not None when the plugin is a slave of a master
        plugin sharing the same physical device.
        """
        self.emit_status(ThreadCommand("show_splash", "Connecting to DPO7254 …"))

        if self.settings.child("controller_status").value() == "Slave":
            # share an existing controller
            if controller is None:
                raise ValueError("Slave mode requires a valid controller.")
            self.controller = controller
        else:
            rm = pyvisa.ResourceManager()
            visa_addr = self.settings.child("connection", "visa_address").value()
            timeout   = self.settings.child("connection", "timeout_ms").value()
            self.controller = rm.open_resource(visa_addr)
            self.controller.timeout = timeout

        # Read and display IDN
        idn = self.controller.query("*IDN?").strip()
        self.settings.child("connection", "idn").setValue(idn)
        logger.info(f"DPO7254 connected: {idn}")

        self.emit_status(ThreadCommand("show_splash", "Configuring scope …"))
        self._configure_scope()

        # Pre-emit dummy data so PyMoDAQ knows how many viewers to create
        dummy_data = self._build_dte(dummy=True)
        self.dte_signal_temp.emit(dummy_data)

        self.emit_status(ThreadCommand("close_splash"))

        return "", True   # (info_string, init_state)

    def close(self):
        """Release the VISA resource."""
        try:
            if self.controller is not None:
                self.controller.write("ACQUIRE:STATE RUN")  # leave scope running
                self.controller.close()
        except Exception as e:
            logger.warning(f"Error closing scope: {e}")

    def commit_settings(self, param):
        """
        Called by PyMoDAQ whenever the user changes a setting in the UI tree.
        Re-pushes the relevant part of the configuration to the scope.
        """
        if not hasattr(self, "controller") or self.controller is None:
            return

        name = param.name()

        # Channel enable/disable or V/div → full re-configure
        if name in ("ch1_enabled", "ch2_enabled", "ch3_enabled", "ch4_enabled",
                    "ch1_scale", "ch2_scale", "ch3_scale", "ch4_scale",
                    "time_per_div"):
            self._configure_scope()
        # VISA address / timeout → nothing to do until re-init
        # (user must re-initialise manually)

    def grab_data(self, Naverage=1, **kwargs):
        """
        Acquire one snapshot from the scope (all active channels).

        This is called by PyMoDAQ for both single-snap and continuous-grab
        modes.  We always do a fresh acquisition (STOP → RUN → OPC).
        """
        scope = self.controller

        # Trigger a fresh single-sequence acquisition
        scope.write("ACQUIRE:STATE STOP")
        scope.write("ACQUIRE:STATE RUN")
        scope.query("*OPC?")

        dte = self._build_dte(dummy=False)
        self.dte_signal.emit(dte)

    # ── internal data builder ─────────────────────────────────────────────────

    def _build_dte(self, dummy: bool = False) -> DataToExport:
        """
        Fetch (or synthesise) waveforms and pack them into a DataToExport.

        Parameters
        ----------
        dummy : bool
            If True, return zero-length placeholder arrays just to tell
            PyMoDAQ how many viewers/channels to create.
        """
        active = self._active_channels
        if not active:
            # Nothing enabled — return an empty export
            return DataToExport("DPO7254", data=[])

        data_from_plugins = []

        for ch in active:
            if dummy:
                time    = np.array([0.0])
                voltage = np.array([0.0])
            else:
                time, voltage = self._read_waveform(ch)

            x_axis = Axis(label="Time", units="s", data=time)

            data_from_plugins.append(
                DataFromPlugins(
                    name=ch,
                    data=[voltage],
                    dim="Data1D",
                    x_axis=x_axis,
                    labels=[f"{ch} (V)"],
                )
            )

        return DataToExport("DPO7254", data=data_from_plugins)


# ── standalone test ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    """Quick smoke-test: connect, grab once, disconnect."""
    from pymodaq.control_modules.viewer_utility_classes import main
    main(__file__)
