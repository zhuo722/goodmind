"use client";

import { useEffect } from "react";

export function useBodyClass(className: string): void {
  useEffect(() => {
    const previous = document.body.className;
    document.body.className = className;
    return () => {
      document.body.className = previous;
    };
  }, [className]);
}

