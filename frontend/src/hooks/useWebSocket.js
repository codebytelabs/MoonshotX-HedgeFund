import { useEffect, useRef, useState, useCallback } from 'react';
import { useAccount } from '../context/AccountContext';

export function useWebSocket() {
  const { wsUrl } = useAccount();
  const wsRef = useRef(null);
  const timerRef = useRef(null);
  const [connected, setConnected] = useState(false);
  const [lastEvent, setLastEvent] = useState(null);

  const connect = useCallback(() => {
    if (!wsUrl) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.close();
    }
    try {
      wsRef.current = new WebSocket(wsUrl);

      wsRef.current.onopen = () => setConnected(true);

      wsRef.current.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data);
          if (data.type !== 'ping') setLastEvent(data);
        } catch (_) {}
      };

      wsRef.current.onclose = () => {
        setConnected(false);
        timerRef.current = setTimeout(connect, 3000);
      };

      wsRef.current.onerror = () => {
        wsRef.current?.close();
      };
    } catch (e) {
      timerRef.current = setTimeout(connect, 5000);
    }
  }, [wsUrl]);

  useEffect(() => {
    setLastEvent(null);
    setConnected(false);
    connect();
    return () => {
      clearTimeout(timerRef.current);
      wsRef.current?.close();
    };
  }, [connect, wsUrl]);

  return { connected, lastEvent };
}
