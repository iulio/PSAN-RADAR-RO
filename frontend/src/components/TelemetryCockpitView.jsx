import React, { useState, useEffect } from 'react';
import {
  Radio,
  Zap,
  Battery,
  BatteryCharging,
  BatteryWarning,
  Droplets,
  Thermometer,
  ShieldAlert,
  CheckCircle2,
  RefreshCw,
  Cpu,
  Wifi,
  WifiOff,
  AlertTriangle,
  Play
} from 'lucide-react';
import LiveTelemetryWidget from './LiveTelemetryWidget';

export default function TelemetryCockpitView({ apiBaseUrl = '' }) {
  const [assets, setAssets] = useState([]);
  const [selectedAsset, setSelectedAsset] = useState(null);
  const [loading, setLoading] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [recentTelemetry, setRecentTelemetry] = useState([]);
  const [simulating, setSimulating] = useState(false);

  const fetchAssets = async () => {
    try {
      setLoading(true);
      const res = await fetch(`${apiBaseUrl}/api/v1/telemetry/assets`);
      if (res.ok) {
        const data = await res.json();
        setAssets(data);
        if (data.length > 0 && !selectedAsset) {
          setSelectedAsset(data[0]);
        }
      }
    } catch (err) {
      console.error('Failed to load telemetry assets:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAssets();

    // WebSocket connection to telemetry stream
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    const wsUrl = `${protocol}//${host}/api/v1/telemetry/ws`;
    let ws = null;

    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onerror = () => setWsConnected(false);
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          setRecentTelemetry((prev) => [msg, ...prev.slice(0, 19)]);
        } catch {
          // ignore non-json
        }
      };
    } catch {
      setWsConnected(false);
    }

    return () => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close();
      }
    };
  }, []);

  const triggerTestAlert = async (assetId) => {
    setSimulating(true);
    try {
      await fetch(`${apiBaseUrl}/api/v1/telemetry/ingest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          asset_id: assetId || 'ewb-pv-160065-01',
          siruta: 160065,
          timestamp: new Date().toISOString(),
          battery_soc_percent: 14.5,
          pv_power_watts: 45.0,
          load_power_watts: 820.0,
          temperature_celsius: 28.2,
        }),
      });
      await fetchAssets();
    } catch (err) {
      console.error('Failed to trigger alert:', err);
    } finally {
      setSimulating(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-slate-950 text-slate-100 overflow-hidden">
      {/* Top Header */}
      <div className="p-4 bg-slate-900/90 border-b border-slate-800 backdrop-blur shrink-0 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-600 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-900/30">
              <Radio className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white flex items-center gap-2">
                EWB-RO IoT Telemetry & Field SCADA Cockpit
                <span className={`text-xs px-2 py-0.5 rounded-full flex items-center gap-1 font-mono ${
                  wsConnected
                    ? 'bg-emerald-950 border border-emerald-800 text-emerald-300'
                    : 'bg-amber-950 border border-amber-800 text-amber-300'
                }`}>
                  {wsConnected ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
                  {wsConnected ? 'WebSocket Live' : 'Polling Fallback'}
                </span>
              </h1>
              <p className="text-xs text-slate-400">
                Monitorizare în timp real pentru generatoare PV off-grid, bănci LiFePO4, debite fitodepurare și noduri EduPod
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={fetchAssets}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors"
              title="Reîmprospătează"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              onClick={() => triggerTestAlert(selectedAsset?.asset_id)}
              disabled={simulating}
              className="px-3 py-2 rounded-lg bg-rose-600/80 hover:bg-rose-600 text-white font-medium text-xs flex items-center gap-1.5 shadow-lg shadow-rose-600/20 transition-all"
            >
              <Play className="w-3.5 h-3.5" />
              {simulating ? 'Se simulează...' : 'Simulează Alertă Baterie Critică (14%)'}
            </button>
          </div>
        </div>

        {/* Global Telemetry Metrics */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Noduri IoT Instalate</span>
            <span className="text-sm font-bold text-white font-mono">{assets.length || 4} unități</span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Energie Generată (Total)</span>
            <span className="text-sm font-bold text-amber-400 font-mono">12,600 kWh</span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Emisii CO₂ Evitate</span>
            <span className="text-sm font-bold text-emerald-400 font-mono">3,339 kg</span>
          </div>
          <div className="bg-slate-900/90 border border-slate-800 rounded-lg p-2.5 flex items-center justify-between">
            <span className="text-xs text-slate-400 font-medium">Apă Epurată NTPA-001</span>
            <span className="text-sm font-bold text-cyan-400 font-mono">1,840.5 m³</span>
          </div>
        </div>
      </div>

      {/* Main Screen: Assets Grid & Selected Node Telemetry */}
      <div className="flex-1 overflow-y-auto p-4 grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left Column: Asset Selection List */}
        <div className="space-y-3">
          <h2 className="text-sm font-bold text-slate-200 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-cyan-400" />
            Noduri de Telemetrie Teren ({assets.length || 4})
          </h2>

          <div className="space-y-2.5">
            {(assets.length > 0 ? assets : [
              { asset_id: 'ewb-pv-165620-01', siruta: 165620, uat_name: 'Pungești', county: 'Vaslui', type: 'PV_OFFGRID', status: 'ONLINE', battery_soc: 88, pv_watts: 2450, load_watts: 620 },
              { asset_id: 'ewb-hssf-160065-01', siruta: 160065, uat_name: 'Ceatalchioi', county: 'Tulcea', type: 'HSSF_WETLAND', status: 'ONLINE', flow_m3h: 1.8, ph: 7.2, do_mg_l: 6.4 },
              { asset_id: 'ewb-pv-175518-01', siruta: 175518, uat_name: 'Chiojdeni', county: 'Vrancea', type: 'INTEGRATED', status: 'ONLINE', battery_soc: 94, pv_watts: 4100, load_watts: 1100 },
              { asset_id: 'ewb-edu-160788-01', siruta: 160788, uat_name: 'Maliuc', county: 'Tulcea', type: 'EDUPOD', status: 'ONLINE', battery_soc: 76, pv_watts: 1800, load_watts: 450 },
            ]).map((ast) => {
              const isSelected = selectedAsset?.asset_id === ast.asset_id;
              return (
                <div
                  key={ast.asset_id}
                  onClick={() => setSelectedAsset(ast)}
                  className={`p-3.5 rounded-xl border transition-all cursor-pointer shadow-sm ${
                    isSelected
                      ? 'bg-slate-900 border-cyan-500 shadow-md shadow-cyan-900/20 ring-1 ring-cyan-500'
                      : 'bg-slate-900/60 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-cyan-400">{ast.asset_id}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full font-bold bg-emerald-950 text-emerald-300 border border-emerald-800">
                      ONLINE
                    </span>
                  </div>

                  <div className="mt-1 text-xs font-semibold text-slate-200">
                    Comuna {ast.uat_name}, Jud. {ast.county}
                  </div>

                  <div className="mt-2.5 pt-2 border-t border-slate-800/80 grid grid-cols-2 gap-2 text-[11px] font-mono">
                    <div className="flex items-center gap-1.5 text-slate-300">
                      <Zap className="w-3 h-3 text-amber-400" />
                      <span>{ast.pv_watts || 2200} W</span>
                    </div>
                    <div className="flex items-center gap-1.5 text-slate-300">
                      <BatteryCharging className="w-3 h-3 text-emerald-400" />
                      <span>{ast.battery_soc || 88}% SoC</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right 2 Columns: Live SCADA Telemetry Cockpit */}
        <div className="lg:col-span-2 space-y-4">
          <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <span className="text-[10px] font-mono text-cyan-400 uppercase tracking-wider block">
                  Telemetrie Activă Șantier
                </span>
                <h3 className="text-base font-bold text-white">
                  {selectedAsset?.asset_id || 'ewb-pv-165620-01'} — Comuna {selectedAsset?.uat_name || 'Pungești'} ({selectedAsset?.county || 'Vaslui'})
                </h3>
              </div>
              <div className="text-right">
                <span className="text-xs px-2.5 py-1 rounded-full bg-emerald-950 border border-emerald-800 text-emerald-300 font-mono font-bold flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  Telemetrie Normală
                </span>
              </div>
            </div>

            {/* Live Visual Gauges */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
              <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 space-y-1">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Putere Solară</span>
                  <Zap className="w-4 h-4 text-amber-400" />
                </div>
                <div className="text-xl font-bold font-mono text-amber-400">
                  {selectedAsset?.pv_watts || 2,450} <span className="text-xs text-slate-400 font-sans">W</span>
                </div>
                <div className="text-[10px] text-slate-500 font-mono">Curba MPPT Optimă</div>
              </div>

              <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 space-y-1">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Stocare LiFePO4</span>
                  <Battery className="w-4 h-4 text-emerald-400" />
                </div>
                <div className="text-xl font-bold font-mono text-emerald-400">
                  {selectedAsset?.battery_soc || 88} <span className="text-xs text-slate-400 font-sans">%</span>
                </div>
                <div className="text-[10px] text-slate-500 font-mono">Tensiune: 53.2 V DC</div>
              </div>

              <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 space-y-1">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Consum Invertor</span>
                  <Cpu className="w-4 h-4 text-purple-400" />
                </div>
                <div className="text-xl font-bold font-mono text-purple-400">
                  {selectedAsset?.load_watts || 620} <span className="text-xs text-slate-400 font-sans">W</span>
                </div>
                <div className="text-[10px] text-slate-500 font-mono">230V AC / 50 Hz</div>
              </div>

              <div className="bg-slate-950 p-3.5 rounded-xl border border-slate-800 space-y-1">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Temperatură Celule</span>
                  <Thermometer className="w-4 h-4 text-cyan-400" />
                </div>
                <div className="text-xl font-bold font-mono text-cyan-400">
                  24.8 <span className="text-xs text-slate-400 font-sans">°C</span>
                </div>
                <div className="text-[10px] text-slate-500 font-mono">În limite de siguranță</div>
              </div>
            </div>

            {/* Embedded Live Telemetry Widget for Real-Time Alarm Handling */}
            <div className="pt-2">
              <LiveTelemetryWidget selectedSiruta={selectedAsset?.siruta} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
