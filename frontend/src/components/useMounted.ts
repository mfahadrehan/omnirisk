import { useEffect, useState } from "react";

// false on the first paint, true one frame later: lets CSS transitions animate from 0 to the real value.
export function useMounted(): boolean {
  const [m, setM] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setM(true));
    return () => cancelAnimationFrame(id);
  }, []);
  return m;
}
