import { Component, ReactNode } from 'react'
export class ErrorBoundary extends Component<{ children: ReactNode }, { error?: Error }> {
  state: { error?: Error } = {}
  static getDerivedStateFromError(error: Error) { return { error } }
  render() { return this.state.error ? <div role="alert" className="p-10 text-center"><h2 className="text-lg font-semibold">This screen crashed</h2><p className="text-sm text-ink-500">{this.state.error.message}</p>
    <button className="mt-4 rounded-xl bg-brand-500 px-4 py-2 text-white" onClick={() => this.setState({ error: undefined })}>Reload screen</button></div> : this.props.children }
}
