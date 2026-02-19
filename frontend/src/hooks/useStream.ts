import { useMemo, useState } from "react";

export function useStream() {
  const [buffer, setBuffer] = useState<string>("");

  const appendToken = (token: string) => {
    setBuffer((prev) => prev + token);
  };

  const reset = () => setBuffer("");

  return useMemo(() => ({ buffer, appendToken, reset }), [buffer]);
}
