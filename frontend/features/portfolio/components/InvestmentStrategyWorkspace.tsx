'use client';

import { useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { apiClient } from '@/services/api';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { Bot, CheckCircle2, Database, ExternalLink, KeyRound, Loader2, Search, ShieldCheck } from 'lucide-react';

type Portfolio = { id: number; name: string; holdings: Array<{ ticker_symbol: string }> };
type Finding = { kind: 'fact' | 'insight' | 'consideration'; statement: string; citations: string[] };
type Source = { id: string; category: string; source: string; data_quality: string; as_of?: string | null; url?: string | null; summary: string };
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
  research_trace: {
    mode: 'live-google-search' | 'public-web-rag' | 'self-contained-rag' | 'portfolio-only';
    api_key_supplied: boolean;
    rag_chunks_retrieved: number;
    live_web_sources_retrieved: number;
    market_sources_retrieved: number;
    news_sources_retrieved: number;
    macro_sources_retrieved: number;
    search_queries: string[];
    synthesis: 'gemini' | 'deterministic-policy-engine';
    live_model?: string | null;
    research_provider?: string | null;
    fallback_reason?: string | null;
    elapsed_ms: number;
  };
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
  const [googleApiKey, setGoogleApiKey] = useState('');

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
        google_api_key: googleApiKey.trim() || null,
        enable_live_search: true,
      });
      return res.data;
    },
  });

  const runStrategy = () => {
    // Never leave an older fallback result on screen while a new keyed request is
    // being attempted. A live-search failure must be visibly a failure.
    strategy.reset();
    strategy.mutate();
  };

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
            <div className="rounded-lg border border-primary/20 bg-primary/5 p-4">
              <div className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-primary" />
                <Label htmlFor="google-gemini-key">Google Gemini API key — optional</Label>
              </div>
              <Input
                id="google-gemini-key"
                name="finpilot-google-gemini-key"
                className="mt-2 font-mono text-xs"
                type="password"
                value={googleApiKey}
                onChange={(e) => setGoogleApiKey(e.target.value)}
                placeholder="Paste your Gemini API key for live Google Search"
                autoComplete="off"
                data-lpignore="true"
                data-1p-ignore="true"
                data-bwignore="true"
                spellCheck={false}
              />
              <p className="mt-2 text-xs leading-5 text-muted-foreground">
                Bring your own key (BYOK). It is sent only with this strategy request, kept in memory, and is not stored by FinPilot.
                With a key, FinPilot first tries Gemini Grounding with Google Search. If the key has no quota or the model is unavailable, it automatically switches to credential-free public web research. Without a key, it still searches current public web sources, then combines them with the user-scoped RAG evidence pack.
              </p>
            </div>
            <div>
              <Label>Question</Label>
              <Textarea className="mt-2 min-h-28" value={question} onChange={(e) => setQuestion(e.target.value)} />
            </div>
            <Button className="w-full" size="lg" disabled={!portfolio || strategy.isPending} onClick={runStrategy}>
              {strategy.isPending ? (
                <><Loader2 className="mr-2 h-4 w-4 animate-spin" />{googleApiKey.trim() ? 'Trying Gemini search, then public web if needed…' : 'Researching market, news, macro + RAG…'}</>
              ) : googleApiKey.trim() ? 'Search web + generate strategy' : 'Research market + RAG + generate strategy'}
            </Button>
            {googleApiKey.trim() && !strategy.isPending && (
              <p className="text-xs leading-5 text-muted-foreground">
                The key is preferred, not required. If Gemini is rate-limited or out of quota, the page will continue with live credential-free public web research and will show that fallback explicitly.
              </p>
            )}
            {strategy.isError && (
              <div className="rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
                <div className="font-semibold">Research request failed.</div>
                <div className="mt-1">{String((strategy.error as any)?.response?.data?.error?.message ?? (strategy.error as any)?.response?.data?.message ?? (strategy.error as any)?.response?.data?.detail ?? strategy.error.message)}</div>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-6">
          {!strategy.data ? (
            <Card>
              <CardContent className="flex min-h-72 flex-col items-center justify-center p-8 text-center">
                <ShieldCheck className="mb-4 h-10 w-10 text-primary" />
                <h2 className="text-xl font-semibold">Ready for research-backed analysis</h2>
                <p className="mt-2 max-w-xl text-sm text-muted-foreground">
                  No key is required. The default path retrieves current market-history metrics, recent financial headlines and macro data from public sources, combines them with user-scoped RAG and authenticated portfolio analytics, then runs the deterministic policy engine if LLM synthesis is unavailable. A Gemini key upgrades the synthesis/search path when quota is available.
                </p>
              </CardContent>
            </Card>
          ) : (
            <>
              <Card className="border-primary/20">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <CardTitle>Executive summary</CardTitle>
                    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${strategy.data.research_trace.mode === 'live-google-search' ? 'bg-emerald-500/10 text-emerald-700' : 'bg-blue-500/10 text-blue-700'}`}>
                      {strategy.data.research_trace.mode === 'live-google-search'
                        ? 'Gemini Google Search + RAG completed'
                        : strategy.data.research_trace.mode === 'public-web-rag'
                          ? 'Public web search + RAG completed'
                          : strategy.data.research_trace.mode === 'self-contained-rag'
                            ? 'Offline RAG fallback generated'
                            : 'Portfolio evidence strategy generated'}
                    </span>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className={`mb-4 rounded-lg border p-3 text-sm leading-6 ${strategy.data.research_trace.mode === 'live-google-search' ? 'border-emerald-500/20 bg-emerald-500/5' : 'border-blue-500/20 bg-blue-500/5'}`}>
                    <span className="font-semibold text-foreground">
                      {strategy.data.research_trace.mode === 'live-google-search' ? 'Gemini live research completed.' : strategy.data.research_trace.mode === 'public-web-rag' ? 'Credential-free live web research completed.' : strategy.data.research_trace.mode === 'self-contained-rag' ? 'Offline RAG fallback completed.' : 'Portfolio evidence mode.'}
                    </span>{' '}
                    <span className="text-muted-foreground">
                      {strategy.data.research_trace.mode === 'live-google-search'
                        ? 'Gemini used Google Search grounding for current public web research, then combined it with portfolio analytics and RAG evidence.'
                        : strategy.data.research_trace.mode === 'public-web-rag'
                          ? 'The agent retrieved current market-history metrics, recent financial headlines and macro evidence from credential-free public sources, combined them with user-scoped RAG and portfolio analytics, and generated the strategy from the resulting evidence bundle.'
                          : strategy.data.research_trace.mode === 'self-contained-rag'
                            ? 'Outbound public web research was unavailable, so the agent transparently used the bundled user-scoped RAG evidence pack.'
                            : 'The agent completed analysis from authenticated portfolio/profile evidence and deterministic analytics.'}
                    </span>
                    {strategy.data.grounding_status === 'limited' && <span className="ml-1 text-xs text-muted-foreground">Technical grounding status: limited because one or more evidence classes were unavailable.</span>}
                  </div>
                  <p className="leading-7">{strategy.data.executive_summary.statement}</p>
                  <p className="mt-3 text-xs text-muted-foreground">Evidence: {strategy.data.executive_summary.citations.join(', ') || 'none'}</p>
                </CardContent>
              </Card>

              <Card className="border-primary/20">
                <CardHeader><CardTitle className="flex items-center gap-2"><Search className="h-5 w-5" /> Research pipeline</CardTitle></CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Research mode</div><div className="mt-1 font-semibold">{strategy.data.research_trace.mode}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">RAG chunks retrieved</div><div className="mt-1 text-xl font-bold">{strategy.data.research_trace.rag_chunks_retrieved}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Web sources retrieved</div><div className="mt-1 text-xl font-bold">{strategy.data.research_trace.live_web_sources_retrieved}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Synthesis</div><div className="mt-1 font-semibold">{strategy.data.research_trace.synthesis === 'gemini' ? 'Gemini evidence synthesis' : 'Deterministic policy engine'}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Market data sources</div><div className="mt-1 text-xl font-bold">{strategy.data.research_trace.market_sources_retrieved}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Recent news sources</div><div className="mt-1 text-xl font-bold">{strategy.data.research_trace.news_sources_retrieved}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Macro sources</div><div className="mt-1 text-xl font-bold">{strategy.data.research_trace.macro_sources_retrieved}</div></div>
                    <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Research time</div><div className="mt-1 font-semibold">{strategy.data.research_trace.elapsed_ms < 1000 ? `${strategy.data.research_trace.elapsed_ms} ms` : `${(strategy.data.research_trace.elapsed_ms / 1000).toFixed(1)} s`}</div></div>
                    {strategy.data.research_trace.live_model && (
                      <div className="rounded-lg border p-3"><div className="text-xs text-muted-foreground">Live Gemini model</div><div className="mt-1 font-semibold">{strategy.data.research_trace.live_model}</div></div>
                    )}
                  </div>
                  {strategy.data.research_trace.research_provider && (
                    <div className="rounded-lg border p-3 text-sm"><span className="font-semibold">Research provider:</span> {strategy.data.research_trace.research_provider}</div>
                  )}
                  {strategy.data.research_trace.fallback_reason && (
                    <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm"><span className="font-semibold">Fallback used:</span> {strategy.data.research_trace.fallback_reason}</div>
                  )}
                  {strategy.data.research_trace.search_queries.length > 0 && (
                    <div>
                      <div className="mb-2 text-sm font-semibold">Search queries executed</div>
                      <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                        {strategy.data.research_trace.search_queries.map((q, i) => <li key={i}>{q}</li>)}
                      </ul>
                    </div>
                  )}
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
                        {s.as_of && <div className="mt-1 text-xs text-muted-foreground">As of: {s.as_of}</div>}
                        {s.url && (
                          <a href={s.url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                            Open web source <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                        <p className="mt-2 line-clamp-5 text-xs leading-5 text-muted-foreground">{s.summary}</p>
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
