'use client';

import * as React from 'react';
import QueryProvider from './QueryProvider';
import { Toaster } from '@/components/ui/sonner';

/**
 * Root providers intentionally avoid next-themes in the assessment build.
 * next-themes injects an inline <script> during SSR; when a browser extension
 * mutates the DOM before hydration, React 19 can regenerate the client tree and
 * report the injected script as a render-time script tag. A deterministic light
 * theme keeps SSR/client markup identical and removes that failure mode.
 */
export function RootProviders({ children }: { children: React.ReactNode }) {
  return (
    <QueryProvider>
      {children}
      <Toaster />
    </QueryProvider>
  );
}
