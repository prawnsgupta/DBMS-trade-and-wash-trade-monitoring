<#
  Manages the project's MongoDB (Docker container "sentinel-mongo", localhost port 27018).

    .\scripts\mongo.ps1 setup   # first time: create the container and add MONGO_URL to .env.local
    .\scripts\mongo.ps1 start
    .\scripts\mongo.ps1 stop
    .\scripts\mongo.ps1 shell   # interactive mongosh on the "sentinel" database
    .\scripts\mongo.ps1 queries # run every query in nosql\queries.js and print the results
#>
param([ValidateSet('setup','start','stop','shell','queries')][string]$Action = 'start')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$name = 'sentinel-mongo'
$envFile = Join-Path $root '.env.local'

function Test-Container { docker ps -a --filter "name=^$name$" --format '{{.Names}}' }

switch ($Action) {
  'setup' {
    if (-not (Test-Container)) {
      docker run -d --name $name -p 127.0.0.1:27018:27017 -v sentinel-mongo-data:/data/db mongo:7 | Out-Null
      if ($LASTEXITCODE -ne 0) { throw 'docker run failed. Is Docker Desktop running?' }
    } else { docker start $name | Out-Null }
    if ((Test-Path $envFile) -and -not (Select-String -Path $envFile -Pattern '^MONGO_URL=' -Quiet)) {
      Add-Content -Path $envFile -Value 'MONGO_URL=mongodb://127.0.0.1:27018' -Encoding ascii
    }
    Write-Host 'MongoDB running on localhost:27018. Restart "npm run dev", then use Sync on the NoSQL page.'
  }
  'start'   { docker start $name | Out-Null; Write-Host 'MongoDB running on localhost:27018.' }
  'stop'    { docker stop $name | Out-Null }
  'shell'   { docker exec -it $name mongosh sentinel }
  'queries' {
    # --file runs the script non-interactively (piping into mongosh would echo a REPL prompt per line)
    docker cp (Join-Path $root 'nosql\queries.js') "${name}:/tmp/queries.js" | Out-Null
    docker exec $name mongosh sentinel --quiet --file /tmp/queries.js
  }
}
