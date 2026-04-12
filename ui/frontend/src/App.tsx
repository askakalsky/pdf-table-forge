import { useState, useEffect, useCallback, useRef } from 'react'
import type { PipelineStatus } from './types'
import { usePipelineApi } from './hooks/usePipelineApi'
import { useLogStream } from './hooks/useLogStream'
import { StageNav } from './components/StageNav'
import { OverviewPanel } from './components/OverviewPanel'
import { FilesPanel } from './components/FilesPanel'
import { SettingsPanel } from './components/SettingsPanel'
import { Stage1Panel } from './components/Stage1Panel'
import { Stage2Panel } from './components/Stage2Panel'
import { Stage3Panel } from './components/Stage3Panel'
import { Stage4Panel } from './components/Stage4Panel'

export type NavStage = 'overview' | 1 | 2 | 3 | 4 | 'files' | 'settings'

export default function App() {
  const [activeStage, setActiveStage] = useState<NavStage>('overview')
  const [pipelineStatus, setPipelineStatus] = useState<PipelineStatus | null>(null)
  const [logRunKey, setLogRunKey] = useState(0)

  const pipeApi = usePipelineApi()
  const pipeApiRef = useRef(pipeApi)
  pipeApiRef.current = pipeApi

  const { lines: logLines, running: logRunning } = useLogStream(logRunKey)

  const refreshStatus = useCallback(async () => {
    const s = await pipeApiRef.current.fetchStatus()
    if (s) setPipelineStatus(s)
  }, [])

  // initial load + 5s polling
  useEffect(() => {
    refreshStatus()
    const id = setInterval(refreshStatus, 5000)
    return () => clearInterval(id)
  }, [refreshStatus])

  const handleRun = useCallback((fn: () => Promise<unknown>) => {
    fn().then(() => {
      setLogRunKey(k => k + 1)
      setTimeout(refreshStatus, 500)
    })
  }, [refreshStatus])

  return (
    <div style={{ display: 'flex', height: '100dvh', overflow: 'hidden' }}>
      <StageNav
        activeStage={activeStage}
        onSelect={setActiveStage}
        status={pipelineStatus}
      />

      <main style={{ flex: 1, overflow: 'auto', padding: 24 }}>
        {activeStage === 'overview' && (
          <OverviewPanel
            status={pipelineStatus}
            onNavigate={setActiveStage}
          />
        )}
        {activeStage === 1 && (
          <Stage1Panel
            status={pipelineStatus?.stage1}
            logLines={logLines}
            logRunning={logRunning}
            onRun={opts => handleRun(() => pipeApi.runStage1(opts) as Promise<unknown>)}
            onStop={() => pipeApi.stopStage1()}
          />
        )}
        {activeStage === 2 && (
          <Stage2Panel
            status={pipelineStatus?.stage2}
            logLines={logLines}
            logRunning={logRunning}
            onRun={opts => handleRun(() => pipeApi.runStage2(opts) as Promise<unknown>)}
            onStop={() => pipeApi.stopStage2()}
          />
        )}
        {activeStage === 3 && (
          <Stage3Panel onStatusChange={refreshStatus} />
        )}
        {activeStage === 4 && (
          <Stage4Panel
            status={pipelineStatus?.stage4}
            logLines={logLines}
            logRunning={logRunning}
            onRun={() => handleRun(() => pipeApi.runStage4() as Promise<unknown>)}
            onStop={() => pipeApi.stopStage4()}
          />
        )}
        {activeStage === 'files' && (
          <FilesPanel />
        )}
        {activeStage === 'settings' && (
          <SettingsPanel />
        )}
      </main>

      <style>{`
        @keyframes spin { to { transform: rotate(360deg); } }
        @keyframes fadeIn { from { opacity: 0; transform: translateX(-50%) translateY(8px); } }
      `}</style>
    </div>
  )
}
