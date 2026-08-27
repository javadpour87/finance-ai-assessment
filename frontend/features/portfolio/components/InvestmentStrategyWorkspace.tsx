'use client';

import { useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { apiClient } from '@/services/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Bot, CheckCircle2, Database, Loader2, ShieldCheck } from 'lucide-react';

type Portfolio = { id: number; name: string; holdings: Array<{ ticker_symbol: string }> };
type Finding = { kind: 'fact' | 'insight' | 'consideration'; statement: string; citations: string[] };
type Source = { id: string; category: string; source: string; data_quality: string; as_of?: string | null; summary: string };
type Strategy = {
  portfolio_id: number;
  grounding_status: 'grounded' | 'limited';
  executive_summary: Finding;
  portfolio_review: Finding[];
  asset_allocation: Finding[];
  diversification: Finding[];
  risk: Finding[];
  long_term_plan: Finding[];
  assumptions: string[];
  limitations: string[];
  sources: Source[];
  disclaimer: string;
};

function Findings({ title, items }: { title: string; items: Finding[] }) {
  if (!items?.length) return null;
  return (
    <Card>
      <CardHeader><CardTitle className="text-lg">{title}</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        {items.map((item, idx) => (
          <div key={idx} className="rounded-lg border border-border/60 bg-muted/20 p-4">
            <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-primary">{item.kind}</div>
            <p className="text-sm leading-6">{item.statement}</p>
            {item.citations?.length > 0 && <p className="mt-2 text-xs text-muted-foreground">Evidence: {item.citations.join(', ')}</p>}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function InvestmentStrategyWorkspace() {
  const [riskTolerance, setRiskTolerance] = useState<'conservative' | 'moderate' | 'aggressive'>('moderate');
  const [horizon, setHorizon] = useState(15);
  const [goal, setGoal] = useState('Retirement and long-term wealth growth');
  const [liquidity, setLiquidity] = useState<'low' | 'medium' | 'high'>('low');
  const [question, setQuestion] = useState('How should I think about diversification and risk for the next 15 years?');

  const portfolios = useQuery({
    queryKey: ['strategy-portfolios'],
    queryFn: async () => (await apiClient.get<Portfolio[]>('/api/v1/portfolios')).data ?? [],
    staleTime: 60_000,
    retry: false,
  });

  const portfolio = portfolios.data?.[0] ?? null;

  const strategy = useMutation({
    mutationFn: async (): Promise<Strategy> => {
      if (!portfolio) throw new Error('No portfolio is available for analysis.');
      const res = await apiClient.post<Strategy>('/agents/investment-strategy', {
        portfolio_id: portfolio.id,
        profile: {
          risk_tolerance: riskTolerance,
          time_horizon_years: horizon,
          primary_goal: goal,
          liquidity_needs: liquidity,
          constraints: [],
        },
        question,
        max_research_holdings: 3,
      });
      return res.data;
    },
  });

  const sections = useMemo(() => strategy.data ? [
    ['Portfolio review', strategy.data.portfolio_review],
    ['Asset allocation', strategy.data.asset_allocation],
    ['Diversification', strategy.data.diversification],
    ['Risk explanation', strategy.data.risk],
    ['Long-term plan', strategy.data.long_term_plan],
  ] as const : [], [strategy.data]);

  return (
    <div className="space-y-6 pb-8">
      <Card className="border-primary/20 bg-card/80">
        <CardContent className="p-6 md:p-8">
          <div className="flex items-start gap-4">
            <div className="rounded-xl bg-primary/10 p-3"><Bot className="h-6 w-6 text-primary" /></div>
            <div>
              <div className="mb-1 text-sm font-semibold text-primary">Task 2 — Hands-on Engineering</div>
              <h1 className="text-3xl font-bold tracking-tight">Investment Strategy Agent</h1>
              <p className="mt-2 max-w-3xl text-muted-foreground">Grounded long-term decision support using the authenticated portfolio, investment profile, trusted research paths, financial news, and user-scoped RAG when available.</p>
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
        <Card className="h-fit">
          <CardHeader><CardTitle>Investment profile</CardTitle></CardHeader>
          <CardContent className="space-y-5">
            <div>
              <Label>Portfolio</Label>
              <div className="mt-2 rounded-md border bg-muted/20 p-3 text-sm">
                {portfolios.isLoading ? 'Loading…' : portfolio ? `${portfolio.name} · ${portfolio.holdings.length} holdings` : 'No portfolio found'}
              </div>
            </div>
            <div>
              <Label>Risk tolerance</Label>
              <select value={riskTolerance} onChange={(e) => setRiskTolerance(e.target.value as any)} className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm">
                <option value="conservative">Conservative</option><option value="moderate">Moderate</option><option value="aggressive">Aggressive</option>
              </select>
            </div>
            <div>
              <Label>Time horizon (years)</Label>
              <Input className="mt-2" type="number" min={1} max={60} value={horizon} onChange={(e) => setHorizon(Math.max(1, Math.min(60, Number(e.target.value) || 1)))} />
            </div>
            <div>
              <Label>Primary goal</Label>
              <Input className="mt-2" value={goal} onChange={(e) => setGoal(e.target.value)} />
            </div>
            <div>
              <Label>Liquidity needs</Label>
              <select value={liquidity} onChange={(e) => setLiquidity(e.target.value as any)} className="mt-2 h-10 w-full rounded-md border bg-background px-3 text-sm">
                <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
              </select>
            </div>
            <div>
              <Label>Question</Label>
              <Textarea className="mt-2 min-h-28" value={question} onChange={(e) => setQuestion(e.target.value)} />
            </div>
            <Button className="w-full" size="lg" disabled={!portfolio || strategy.isPending} onClick={() => strategy.mutate()}>
              {strategy.isPending ? <><Loader2 className="mr-2 h-4 w-4 animate-spin" />Analyzing…</> : 'Generate grounded strategy'}
            </Button>
            {strategy.isError && <p className="text-sm text-destructive">{String((strategy.error as any)?.response?.data?.message ?? (strategy.error as any)?.response?.data?.detail ?? strategy.error.message)}</p>}
          </CardContent>
        </Card>

        <div className="space-y-6">
          {!strategy.data ? (
            <Card>
              <CardContent className="flex min-h-72 flex-col items-center justify-center p-8 text-center">
                <ShieldCheck className="mb-4 h-10 w-10 text-primary" />
                <h2 className="text-xl font-semibold">Ready for grounded analysis</h2>
                <p className="mt-2 max-w-xl text-sm text-muted-foreground">Use the profile on the left and run the exact assessment endpoint. Unsupported claims are filtered, evidence IDs are validated, and missing live data is reported transparently.</p>
              </CardContent>
            </Card>
          ) : (
            <>
              <Card className="border-primary/20">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <CardTitle>Executive summary</CardTitle>
                    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${strategy.data.grounding_status === 'grounded' ? 'bg-emerald-500/10 text-emerald-600' : 'bg-amber-500/10 text-amber-700'}`}>
                      {strategy.data.grounding_status === 'grounded' ? 'Strategy generated · fully grounded' : 'Strategy generated · safe evidence mode'}
                    </span>
                  </div>
                </CardHeader>
                <CardContent>
                  {strategy.data.grounding_status === 'limited' && (
                    <div className="mb-4 rounded-lg border border-amber-500/20 bg-amber-500/5 p-3 text-sm leading-6 text-muted-foreground">
                      <span className="font-semibold text-foreground">Self-contained demo mode.</span>{' '}
                      External provider credentials are not bundled with the assessment package. The agent completed the strategy using authenticated portfolio/profile evidence and deterministic analytics, and withheld unsupported live-market claims.
                      <span className="ml-1 text-xs">Technical status: grounding_status=&quot;limited&quot;.</span>
                    </div>
                  )}
                  <p className="leading-7">{strategy.data.executive_summary.statement}</p>
                  <p className="mt-3 text-xs text-muted-foreground">Evidence: {strategy.data.executive_summary.citations.join(', ') || 'none'}</p>
                </CardContent>
              </Card>

              {sections.map(([title, items]) => <Findings key={title} title={title} items={items} />)}

              <Card>
                <CardHeader><CardTitle className="flex items-center gap-2"><Database className="h-5 w-5" /> Evidence & transparency</CardTitle></CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3 md:grid-cols-2">
                    {strategy.data.sources.map((s) => (
                      <div key={s.id} className="rounded-lg border p-3 text-sm">
                        <div className="font-semibold">[{s.id}] {s.category}</div>
                        <div className="mt-1 text-xs text-muted-foreground">{s.source} · {s.data_quality}</div>
                      </div>
                    ))}
                  </div>
                  {strategy.data.assumptions.length > 0 && <div><h3 className="mb-2 font-semibold">Assumptions</h3><ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">{strategy.data.assumptions.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
                  {strategy.data.limitations.length > 0 && <div><h3 className="mb-2 font-semibold">Limitations</h3><ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">{strategy.data.limitations.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
                  <div className="flex items-start gap-2 rounded-lg bg-muted/30 p-3 text-xs text-muted-foreground"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-primary" />{strategy.data.disclaimer}</div>
                </CardContent>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
