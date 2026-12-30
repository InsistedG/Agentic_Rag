param(
    [string]$KnowledgeRoot = $(if ($env:RAG_KNOWLEDGE_ROOT) { $env:RAG_KNOWLEDGE_ROOT } else { Join-Path $PSScriptRoot 'knowledge' }),
    [switch]$UseProcessKey,
    [switch]$NoMemory,
    [switch]$NoRecovery,
    [switch]$IsolateBge
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $KnowledgeRoot '.venv\Scripts\python.exe'
$config = Join-Path $KnowledgeRoot '.env'
foreach ($path in @($python, $config)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw 'Specify -KnowledgeRoot with a local .venv and .env' }
}
$oldKey = $env:DEEPSEEK_API_KEY
$oldPath = $env:PYTHONPATH
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not $UseProcessKey) {
        $secure = Read-Host 'DeepSeek API key' -AsSecureString
        $env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new('', $secure).Password
    }
    if (-not $env:DEEPSEEK_API_KEY) { throw 'DEEPSEEK_API_KEY required' }
    Write-Output 'Local manual service: http://127.0.0.1:18781/front/chat.html'
    $memoryArgs = @()
    if (-not $NoMemory) {
        $env:PYTHONPATH = Join-Path $PSScriptRoot 'knowledge\temp_data\preview\mem0'
        $memoryArgs = @('--memory-dir', (Join-Path $env:LOCALAPPDATA 'ShopkeeperBrain\ManualDevices'))
    }
    $runArgs = @()
    if (-not $NoRecovery) {
        $plugins = Join-Path $PSScriptRoot 'knowledge\temp_data\preview\sqlite'
        $env:PYTHONPATH = (@($plugins,$env:PYTHONPATH) | Where-Object { $_ }) -join ';'
        $runArgs = @('--run-dir', (Join-Path $env:LOCALAPPDATA 'ShopkeeperBrain\ManualRuns'))
    }
    $module = if ($IsolateBge) { 'knowledge.api.isolated_manual' } else { 'knowledge.api.live_manual' }
    & $python -B -u -m $module --config $config @memoryArgs @runArgs
    if ($LASTEXITCODE) { throw 'Local manual service failed' }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:DEEPSEEK_API_KEY = $oldKey
    Pop-Location
}
