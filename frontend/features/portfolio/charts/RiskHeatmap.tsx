"use client";

import React from 'react';
import ReactECharts from 'echarts-for-react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { usePortfolioAllocation } from '../api/queries';
import { WidgetError } from '@/features/dashboard/components/WidgetError';
import { Skeleton } from '@/components/ui/skeleton';

export function RiskHeatmap() {
  const { data, isLoading, isError, refetch } = usePortfolioAllocation('sector');

  if (isError) {
    return <WidgetError title="Heatmap Error" message="Failed to load risk heatmap." onRetry={refetch} />;
  }

  const safeData = (data ?? []).filter(
    (item) => Number.isFinite(item.value) && item.value > 0
  );

  const getOption = () => {
    const maxVal = Math.max(1, ...safeData.map((d) => d.value));
    return {
      animation: false,
      tooltip: {
        position: 'top',
        formatter: (params: any) => `${params.name}: ${params.value}%`,
      },
      visualMap: {
        min: 0,
        max: maxVal,
        calculable: false,
        orient: 'horizontal',
        left: 'center',
        bottom: '0%',
        inRange: { color: ['#cde4fa', '#4f46e5', '#312e81'] },
      },
      series: [{
        name: 'Risk Map',
        type: 'treemap',
        label: { show: true, formatter: '{b}' },
        itemStyle: { borderColor: 'transparent' },
        roam: false,
        nodeClick: false,
        data: safeData.map((item) => ({ name: item.name, value: item.value })),
      }],
    };
  };

  return (
    <Card className="col-span-full bg-card/60 backdrop-blur-lg border-white/10 shadow-lg h-[400px] flex flex-col">
      <CardHeader className="pb-2">
        <CardTitle className="text-lg font-semibold">Sector Exposure</CardTitle>
      </CardHeader>
      <CardContent className="flex-1 w-full min-h-0 relative">
        {isLoading ? (
          <div className="absolute inset-0 flex items-center justify-center p-4">
            <Skeleton className="h-full w-full rounded-md" />
          </div>
        ) : safeData.length === 0 ? (
          <div className="h-full flex items-center justify-center text-sm text-muted-foreground">
            No sector exposure data yet. Add holdings to populate this chart.
          </div>
        ) : (
          <ReactECharts
            option={getOption()}
            notMerge
            lazyUpdate
            style={{ height: '100%', width: '100%' }}
            opts={{ renderer: 'canvas' }}
          />
        )}
      </CardContent>
    </Card>
  );
}
