import { Metadata } from 'next';
import { InvestmentStrategyWorkspace } from '@/features/portfolio/components/InvestmentStrategyWorkspace';

export const metadata: Metadata = {
  title: 'Investment Strategy | FinPilot AI',
  description: 'Grounded long-term investment strategy agent.',
};

export default function InvestmentStrategyPage() {
  return <InvestmentStrategyWorkspace />;
}
