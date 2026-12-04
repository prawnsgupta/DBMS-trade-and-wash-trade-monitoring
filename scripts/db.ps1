<#
  Manages a project-local PostgreSQL server (data in .pgdata, port 5433, localhost only).
  It does not touch any PostgreSQL service already installed on this machine.

    .\scripts\db.ps1 setup   # first time: create cluster, database, schema, .env.local
    .\scripts\db.ps1 start
    .\scripts\db.ps1 stop
    .\scripts\db.ps1 psql    # interactive SQL shell on the project database
    .\scripts\db.ps1 reset   # DELETES the project database and rebuilds it with the sample data
#>
param([ValidateSet('setup','start','stop','status','psql','reset')][string]$Action = 'start')

$ErrorActionPreference = 'Stop'
$root    = Split-Path $PSScriptRoot -Parent
$data    = Join-Path $root '.pgdata'
$logFile = Join-Path $root '.pgdata.log'
$envFile = Join-Path $root '.env.local'
$port    = 5433
$dbName  = 'surveillance'

# Locate the PostgreSQL binaries: PG_BIN, then PATH, then an installed Windows service.
function Find-PgBin {
  if ($env:PG_BIN) { return $env:PG_BIN }
  $cmd = Get-Command pg_ctl -ErrorAction SilentlyContinue
  if ($cmd) { return Split-Path $cmd.Source }
  $svc = Get-CimInstance Win32_Service | Where-Object { $_.Name -like 'postgresql*' } | Select-Object -First 1
  if ($svc -and $svc.PathName -match '^"([^"]+)pg_ctl\.exe"') { return $Matches[1].TrimEnd('\') }
  throw 'PostgreSQL binaries not found. Set $env:PG_BIN to the PostgreSQL bin folder.'
}
$bin = Find-PgBin

function Test-Running { & "$bin\pg_ctl.exe" -D $data status *> $null; return $LASTEXITCODE -eq 0 }

function Start-Db {
  if (-not (Test-Path "$data\PG_VERSION")) { throw 'No database yet. Run: .\scripts\db.ps1 setup' }
  if (Test-Running) { Write-Host "PostgreSQL already running on port $port."; return }
  # Start-Process keeps the server from holding this console's output handles open.
  $p = Start-Process -FilePath "$bin\pg_ctl.exe" -ArgumentList "-D `"$data`" -l `"$logFile`" -w start" -WindowStyle Hidden -PassThru
  $null = $p.Handle
  $p.WaitForExit()
  if ($p.ExitCode -ne 0) { throw "PostgreSQL failed to start. See $logFile" }
  Write-Host "PostgreSQL running on localhost:$port."
}

function Set-PgPassword {
  $line = Get-Content $envFile | Where-Object { $_ -like 'DATABASE_URL=*' } | Select-Object -First 1
  if ($line -notmatch '://postgres:([^@]+)@') { throw 'DATABASE_URL with a password not found in .env.local' }
  $env:PGPASSWORD = $Matches[1]
}

function Invoke-Sql([string]$File) {
  & "$bin\psql.exe" -h localhost -p $port -U postgres -d $dbName -v ON_ERROR_STOP=1 -q -f $File
  if ($LASTEXITCODE -ne 0) { throw "Applying $File failed." }
}

switch ($Action) {
  'setup' {
    if (-not (Test-Path "$data\PG_VERSION")) {
      if (Test-Path $envFile) { throw '.env.local already exists. Move it aside before running setup.' }
      $password = [guid]::NewGuid().ToString('N')
      $pwFile = Join-Path $env:TEMP "pg-$([guid]::NewGuid().ToString('N')).txt"
      Set-Content -Path $pwFile -Value $password -Encoding ascii
      try {
        & "$bin\initdb.exe" -D $data -U postgres -E UTF8 --locale=C --auth=scram-sha-256 "--pwfile=$pwFile" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'initdb failed.' }
      } finally { Remove-Item $pwFile -Force }
      Add-Content -Path "$data\postgresql.conf" -Value "`nport = $port`nlisten_addresses = 'localhost'" -Encoding ascii
      Set-Content -Path $envFile -Encoding ascii -Value @(
        "DATABASE_URL=postgresql://postgres:$password@localhost:$port/$dbName",
        'OLLAMA_URL=http://127.0.0.1:11434',
        'RAG_CHAT_MODEL=llama3.1:8b',
        'RAG_EMBED_MODEL=nomic-embed-text'
      )
    }
    Start-Db
    Set-PgPassword
    $exists = & "$bin\psql.exe" -h localhost -p $port -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$dbName'"
    if ($exists -ne '1') {
      & "$bin\createdb.exe" -h localhost -p $port -U postgres $dbName
      if ($LASTEXITCODE -ne 0) { throw 'createdb failed.' }
    }
    $seeded = & "$bin\psql.exe" -h localhost -p $port -U postgres -d $dbName -tAc "SELECT to_regclass('public.accounts') IS NOT NULL"
    # schema.sql seeds sample rows, so it is applied only to an empty database.
    if ($seeded -ne 't') { Invoke-Sql (Join-Path $root 'schema.sql') }
    Invoke-Sql (Join-Path $root 'rag.sql')
    Invoke-Sql (Join-Path $root 'ring.sql')
    Invoke-Sql (Join-Path $root 'constraints.sql')
    Write-Host "Database '$dbName' is ready. Connection string is in .env.local."
  }
  'reset' {
    Start-Db
    Set-PgPassword
    & "$bin\dropdb.exe" -h localhost -p $port -U postgres --if-exists --force $dbName
    if ($LASTEXITCODE -ne 0) { throw 'dropdb failed.' }
    & $PSCommandPath setup
  }
  'start'  { Start-Db }
  'stop'   { if (Test-Running) { & "$bin\pg_ctl.exe" -D $data -m fast stop } else { Write-Host 'PostgreSQL is not running.' } }
  'status' { & "$bin\pg_ctl.exe" -D $data status }
  'psql'   { Start-Db; Set-PgPassword; & "$bin\psql.exe" -h localhost -p $port -U postgres -d $dbName }
}
