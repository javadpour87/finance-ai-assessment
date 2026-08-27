'use client';

import Link from 'next/link';
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '@/services/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Briefcase, ArrowRight, ShieldCheck } from 'lucide-react';

type Holding = {
  id: number;
  ticker_symbol: string;
  asset_type: string;
  quantity: number;
  average_buy_price: number;
  cost_basis: number;
};

type Portfolio = {
  id: number;
  name: string;
  description?: string | null;
  currency: string;
  holdings: Holding[];
};

export function AssessmentPortfolioView() {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['assessment-portfolio'],
    queryFn: async () => {
      // Deliberately use the lightweight portfolio resource only.  It already
      // contains authenticated holdings and avoids slow external market calls.
      const res = await apiClient.get<Portfolio[]>('/api/v1/portfolios');
      return (res.data ?? [])[0] ?? null;
    },
    staleTime: 60_000,
    retry: false,
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="h-32 animate-pulse rounded-xl bg-muted/40" />
        <div className="h-64 animate-pulse rounded-xl bg-muted/40" />
      </div>
    );
  }

  if (isError) {
    return (
      <Card>
        <CardHeader><CardTitle>Portfolio unavailable</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">{String((error as any)?.message ?? 'Failed to load portfolio.')}</p>
          <Button onClick={() => refetch()}>Retry</Button>
        </CardContent>
      </Card>
    );
  }

  if (!data) {
    return (
      <Card>
        <CardHeader><CardTitle>No portfolio yet</CardTitle></CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">The assessment demo account is seeded with a portfolio. Re-run the launcher if it is missing.</p>
        </CardContent>
      </Card>
    );
  }

  const totalCost = data.holdings.reduce((sum, h) => sum + Number(h.cost_basis || 0), 0);

  return (
    <div className="space-y-6">
      <Card className="border-primary/20 bg-card/80">
        <CardContent className="p-6 md:p-8">
          <div className="flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
            <div>
              <div className="mb-2 flex items-center gap-2 text-sm text-primary">
                <ShieldCheck className="h-4 w-4" /> Authenticated portfolio
              </div>
              <h1 className="text-3xl font-bold tracking-tight">{data.name}</h1>
              <p className="mt-2 max-w-2xl text-muted-foreground">
                {data.description || 'Portfolio data used by the Investment Strategy Agent.'}
              </p>
            </div>
            <Button asChild size="lg">
              <Link href="/investment-strategy">
                Open Investment Strategy <ArrowRight className="ml-2 h-4 w-4" />
              </Link>
            </Button>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 md:grid-cols-3">
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">Portfolio ID</CardTitle></CardHeader><CardContent className="text-2xl font-bold">{data.id}</CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">Holdings</CardTitle></CardHeader><CardContent className="text-2xl font-bold">{data.holdings.length}</CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">Recorded cost basis</CardTitle></CardHeader><CardContent className="text-2xl font-bold">{new Intl.NumberFormat('en-US', { style: 'currency', currency: data.currency || 'USD' }).format(totalCost)}</CardContent></Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Briefcase className="h-5 w-5" /> Holdings</CardTitle>
        </CardHeader>
        <CardContent>
          {data.holdings.length === 0 ? (
            <p className="text-sm text-muted-foreground">No holdings found.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b text-left text-muted-foreground">
                  <tr><th className="py-3 pr-4">Ticker</th><th className="py-3 pr-4">Type</th><th className="py-3 pr-4">Quantity</th><th className="py-3 pr-4">Average cost</th><th className="py-3">Cost basis</th></tr>
                </thead>
                <tbody>
                  {data.holdings.map((h) => (
                    <tr key={h.id} className="border-b border-border/50 last:border-0">
                      <td className="py-4 pr-4 font-semibold">{h.ticker_symbol}</td>
                      <td className="py-4 pr-4">{h.asset_type}</td>
                      <td className="py-4 pr-4">{h.quantity}</td>
                      <td className="py-4 pr-4">${Number(h.average_buy_price).toFixed(2)}</td>
                      <td className="py-4">${Number(h.cost_basis).toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
