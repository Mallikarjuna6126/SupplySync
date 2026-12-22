import { useCallback, useEffect, useState } from 'react';
import { extractErrorMessage, supplySyncApi } from '../services/api';

const STORAGE_KEY = 'supplysync_active_sim_id';

export function useSimulation() {
  const [scenarios, setScenarios] = useState([]);
  const [recentSimulations, setRecentSimulations] = useState([]);
  const [simState, setSimState] = useState(null);
  const [history, setHistory] = useState({ negotiations: [], events: [] });
  const [comparison, setComparison] = useState(null);
  const [backendStatus, setBackendStatus] = useState('checking');
  const [loading, setLoading] = useState(false);
  const [actionLabel, setActionLabel] = useState('');
  const [error, setError] = useState('');

  const hydrateSimulation = useCallback(async (simId) => {
    const [stateData, histData, compData] = await Promise.all([
      supplySyncApi.getState(simId),
      supplySyncApi.getHistory(simId),
      supplySyncApi.getComparison(simId),
    ]);
    setSimState(stateData);
    setHistory(histData);
    setComparison(compData);
    localStorage.setItem(STORAGE_KEY, simId);
    try {
      const list = await supplySyncApi.listSimulations();
      setRecentSimulations(list.simulations || []);
    } catch {
      // non-fatal
    }
  }, []);

  const refreshAll = useCallback(async () => {
    if (!simState?.simulation_id) return;
    setLoading(true);
    setActionLabel('Refreshing state...');
    setError('');
    try {
      await hydrateSimulation(simState.simulation_id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
      setActionLabel('');
    }
  }, [hydrateSimulation, simState?.simulation_id]);

  // Initial bootstrap: health check, scenarios, recent simulations, resume last active sim
  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        await supplySyncApi.health();
        if (!mounted) return;
        setBackendStatus('ok');

        const [scRes, listRes] = await Promise.all([
          supplySyncApi.getScenarios(),
          supplySyncApi.listSimulations(),
        ]);
        if (!mounted) return;
        setScenarios(scRes.scenarios || []);
        setRecentSimulations(listRes.simulations || []);

        const savedId = localStorage.getItem(STORAGE_KEY);
        if (savedId) {
          try {
            await hydrateSimulation(savedId);
          } catch {
            localStorage.removeItem(STORAGE_KEY);
          }
        }
      } catch (err) {
        if (!mounted) return;
        setBackendStatus('offline');
        setError(`Backend unreachable: ${extractErrorMessage(err)}`);
      }
    })();
    return () => {
      mounted = false;
    };
  }, [hydrateSimulation]);

  const runAction = useCallback(async (label, fn) => {
    setLoading(true);
    setActionLabel(label);
    setError('');
    try {
      return await fn();
    } catch (err) {
      setError(extractErrorMessage(err));
      return null;
    } finally {
      setLoading(false);
      setActionLabel('');
    }
  }, []);

  const createSimulation = useCallback(
    (payload) =>
      runAction('Creating simulation...', async () => {
        const created = await supplySyncApi.createSimulation(payload);
        await hydrateSimulation(created.simulation_id);
        return created;
      }),
    [hydrateSimulation, runAction]
  );

  const selectSimulation = useCallback(
    (simId) =>
      runAction('Loading simulation...', async () => {
        await hydrateSimulation(simId);
      }),
    [hydrateSimulation, runAction]
  );

  const startNegotiation = useCallback(
    () =>
      runAction('Running multi-agent negotiation...', async () => {
        if (!simState?.simulation_id) return null;
        await supplySyncApi.startSimulation(simState.simulation_id);
        await hydrateSimulation(simState.simulation_id);
      }),
    [hydrateSimulation, runAction, simState?.simulation_id]
  );

  const triggerShock = useCallback(
    (newStock, reason) =>
      runAction('Applying supplier inventory shock...', async () => {
        if (!simState?.simulation_id) return null;
        await supplySyncApi.applyShock(simState.simulation_id, {
          new_stock: Number(newStock),
          reason,
        });
        await hydrateSimulation(simState.simulation_id);
      }),
    [hydrateSimulation, runAction, simState?.simulation_id]
  );

  const triggerReplan = useCallback(
    () =>
      runAction('Executing renegotiation chain...', async () => {
        if (!simState?.simulation_id) return null;
        await supplySyncApi.replan(simState.simulation_id);
        await hydrateSimulation(simState.simulation_id);
      }),
    [hydrateSimulation, runAction, simState?.simulation_id]
  );

  const fetchComparison = useCallback(
    () =>
      runAction('Refreshing centralized planner comparison...', async () => {
        if (!simState?.simulation_id) return null;
        const comp = await supplySyncApi.getComparison(simState.simulation_id);
        setComparison(comp);
        return comp;
      }),
    [runAction, simState?.simulation_id]
  );

  const resetSimulation = useCallback(
    () =>
      runAction('Resetting simulation...', async () => {
        if (!simState?.simulation_id) return null;
        await supplySyncApi.resetSimulation(simState.simulation_id);
        await hydrateSimulation(simState.simulation_id);
      }),
    [hydrateSimulation, runAction, simState?.simulation_id]
  );

  return {
    scenarios,
    recentSimulations,
    simState,
    history,
    comparison,
    backendStatus,
    loading,
    actionLabel,
    error,
    setError,
    refreshAll,
    createSimulation,
    selectSimulation,
    startNegotiation,
    triggerShock,
    triggerReplan,
    fetchComparison,
    resetSimulation,
  };
}
