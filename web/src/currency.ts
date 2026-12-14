import { createContext, useContext, useMemo } from "react";

export const Currency = createContext("USD");

export function useMoney() {
  const currency = useContext(Currency);
  return useMemo(() => {
    const format = new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 });
    return (value: number) => format.format(value);
  }, [currency]);
}
