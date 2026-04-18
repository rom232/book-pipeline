$ErrorActionPreference = "Stop"

$script:PipelineProgressState = @{
    TotalSteps = 0
    CurrentStep = 0
    Status = ""
    LastSignature = ""
    LineVisible = $false
    LastRenderLength = 0
}

function Get-PipelineProgressStatus {
    if ($script:PipelineProgressState.TotalSteps -le 0) {
        return ""
    }

    $stepLabel = "$($script:PipelineProgressState.CurrentStep)/$($script:PipelineProgressState.TotalSteps)"
    if ([string]::IsNullOrWhiteSpace($script:PipelineProgressState.Status)) {
        return "Etapa $stepLabel"
    }

    return "Etapa $stepLabel | $($script:PipelineProgressState.Status)"
}

function Get-PipelineErrorLogPath {
    param(
        [string]$BookRoot,
        [string]$Slug
    )

    if (-not [string]::IsNullOrWhiteSpace($BookRoot) -and (Test-Path $BookRoot)) {
        $logsDir = Join-Path $BookRoot "logs"
    }
    else {
        $booksRoot = Join-Path $PSScriptRoot "books"
        Ensure-Directory $booksRoot
        $logsDir = Join-Path $booksRoot "_errors"
    }

    Ensure-Directory $logsDir

    $timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
    if (-not [string]::IsNullOrWhiteSpace($Slug)) {
        $safeSlug = Convert-ToSlug -Text $Slug
        return Join-Path $logsDir "pipeline-error-$timestamp-$safeSlug.log"
    }

    return Join-Path $logsDir "pipeline-error-$timestamp.log"
}

function Save-PipelineErrorLog {
    param(
        [Parameter(Mandatory = $true)]
        [System.Management.Automation.ErrorRecord]$ErrorRecord,

        [string]$BookRoot,
        [string]$Slug
    )

    $logPath = Get-PipelineErrorLogPath -BookRoot $BookRoot -Slug $Slug
    $status = Get-PipelineProgressStatus
    $exceptionMessage = if ($null -ne $ErrorRecord.Exception) { $ErrorRecord.Exception.Message } else { $ErrorRecord.ToString() }
    $scriptStack = if ([string]::IsNullOrWhiteSpace($ErrorRecord.ScriptStackTrace)) { "(sem stack)" } else { $ErrorRecord.ScriptStackTrace }

    $content = @(
        "timestamp: $((Get-Date).ToString('s'))"
        "status: $status"
        "slug: $Slug"
        "book_root: $BookRoot"
        ""
        "message:"
        $exceptionMessage
        ""
        "details:"
        $ErrorRecord.ToString()
        ""
        "script_stack:"
        $scriptStack
    ) -join [Environment]::NewLine

    Set-Content -Path $logPath -Value $content -Encoding UTF8

    $logDir = Split-Path -Path $logPath -Parent
    if (-not [string]::IsNullOrWhiteSpace($logDir)) {
        $latestInDir = Join-Path $logDir "latest-error.log"
        Set-Content -Path $latestInDir -Value $content -Encoding UTF8
    }

    $booksRoot = Join-Path $PSScriptRoot "books"
    Ensure-Directory $booksRoot
    $globalErrorsDir = Join-Path $booksRoot "_errors"
    Ensure-Directory $globalErrorsDir
    $globalLatest = Join-Path $globalErrorsDir "latest-error.log"
    Set-Content -Path $globalLatest -Value $content -Encoding UTF8

    return $logPath
}

function Clear-PipelineProgress {
    if ($script:PipelineProgressState.LineVisible) {
        Write-Host ""
        $script:PipelineProgressState.LineVisible = $false
        $script:PipelineProgressState.LastRenderLength = 0
    }

    $script:PipelineProgressState.LastSignature = ""
}

function Format-PipelineProgressLine {
    param(
        [Parameter(Mandatory = $true)]
        [int]$Percent,

        [Parameter(Mandatory = $true)]
        [string]$Status
    )

    $barWidth = 24
    $filled = [int][Math]::Round(($Percent / 100) * $barWidth)
    if ($filled -lt 0) { $filled = 0 }
    if ($filled -gt $barWidth) { $filled = $barWidth }

    $empty = $barWidth - $filled
    $bar = ("#" * $filled) + ("-" * $empty)

    return "[{0,3}%] [{1}] {2}" -f $Percent, $bar, $Status
}

function Break-PipelineProgressLine {
    if ($script:PipelineProgressState.LineVisible) {
        Write-Host ""
        $script:PipelineProgressState.LineVisible = $false
        $script:PipelineProgressState.LastRenderLength = 0
    }
}

function Show-PipelineProgress {
    if ($script:PipelineProgressState.TotalSteps -le 0) {
        return
    }

    $percent = [int](($script:PipelineProgressState.CurrentStep / $script:PipelineProgressState.TotalSteps) * 100)
    if ($percent -lt 0) { $percent = 0 }
    if ($percent -gt 100) { $percent = 100 }

    $status = Get-PipelineProgressStatus
    $signature = "$percent|$status"

    if ($signature -eq $script:PipelineProgressState.LastSignature) {
        return
    }

    $line = Format-PipelineProgressLine -Percent $percent -Status $status
    $previousLength = $script:PipelineProgressState.LastRenderLength
    $padding = ""
    if ($previousLength -gt $line.Length) {
        $padding = " " * ($previousLength - $line.Length)
    }

    Write-Host -NoNewline ("`r$line$padding") -ForegroundColor DarkCyan

    $script:PipelineProgressState.LastSignature = $signature
    $script:PipelineProgressState.LineVisible = $true
    $script:PipelineProgressState.LastRenderLength = [Math]::Max($previousLength, $line.Length)
}

function Write-Info {
    param([string]$Message)
    Break-PipelineProgressLine
    Write-Host "[INFO] $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Break-PipelineProgressLine
    Write-Host "[OK]   $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Message)
    Break-PipelineProgressLine
    Write-Host "[WARN] $Message" -ForegroundColor Yellow
}

function Write-SectionBreak {
    Break-PipelineProgressLine
    Write-Host ""
}

function Set-PipelineProgressStep {
    param(
        [Parameter(Mandatory = $true)]
        [int]$CurrentStep,

        [Parameter(Mandatory = $true)]
        [int]$TotalSteps,

        [Parameter(Mandatory = $true)]
        [string]$Status
    )

    $script:PipelineProgressState.TotalSteps = $TotalSteps
    $script:PipelineProgressState.CurrentStep = $CurrentStep
    $script:PipelineProgressState.Status = $Status

    Show-PipelineProgress
}

function Complete-PipelineProgress {
    $script:PipelineProgressState.CurrentStep = $script:PipelineProgressState.TotalSteps
    Show-PipelineProgress
    Break-PipelineProgressLine
    $script:PipelineProgressState.TotalSteps = 0
    $script:PipelineProgressState.CurrentStep = 0
    $script:PipelineProgressState.Status = ""
    Clear-PipelineProgress
}

function Ensure-EpubLibrary {
    $path = [Environment]::GetEnvironmentVariable("EPUB_LIBRARY", "User")

    if (-not [string]::IsNullOrWhiteSpace($path) -and (Test-Path $path)) {
        $env:EPUB_LIBRARY = $path
        Write-Ok "EPUB_LIBRARY encontrada: $path"
        return $path
    }

    Write-Warn "EPUB_LIBRARY nao esta configurada ou aponta para pasta inexistente."
    Write-Info "Abrindo seletor de pasta..."

    Add-Type -AssemblyName System.Windows.Forms

    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = "Selecione a pasta raiz da sua biblioteca EPUB"
    $dialog.ShowNewFolderButton = $false

    $result = $dialog.ShowDialog()

    if ($result -ne [System.Windows.Forms.DialogResult]::OK) {
        throw "Nenhuma pasta foi selecionada."
    }

    $selectedPath = $dialog.SelectedPath

    if ([string]::IsNullOrWhiteSpace($selectedPath)) {
        throw "A pasta selecionada e invalida."
    }

    [Environment]::SetEnvironmentVariable("EPUB_LIBRARY", $selectedPath, "User")
    Write-Ok "EPUB_LIBRARY salva com sucesso: $selectedPath"

    $reloadedPath = [Environment]::GetEnvironmentVariable("EPUB_LIBRARY", "User")

    if ([string]::IsNullOrWhiteSpace($reloadedPath)) {
        throw "Nao foi possivel reler EPUB_LIBRARY apos salvar."
    }

    if (-not (Test-Path $reloadedPath)) {
        throw "A pasta salva em EPUB_LIBRARY nao existe: $reloadedPath"
    }

    $env:EPUB_LIBRARY = $reloadedPath
    return $reloadedPath
}

function Ensure-ToolsScript {
    $scriptPath = Join-Path $PSScriptRoot "tools\list_epubs.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-ConvertScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\convert_epub.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de conversao nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-CleanTextScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\clean_text.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de limpeza nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-AnalyzeEpubScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\analyze_epub.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de analise EPUB nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-ExtractSectionsScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\extract_sections.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de extracao de sections nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-CleanSectionsScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\clean_sections.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de limpeza de sections nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-SelectSectionsScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\select_sections.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de selecao de corpus nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Get-ChunkCorpusScriptPath {
    $scriptPath = Join-Path $PSScriptRoot "tools\chunk_corpus.py"

    if (-not (Test-Path $scriptPath)) {
        throw "Script Python de chunking do corpus nao encontrado: $scriptPath"
    }

    return $scriptPath
}

function Ensure-Directory {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        New-Item -ItemType Directory -Path $Path | Out-Null
    }
}

function Convert-ToSlug {
    param([string]$Text)

    if ([string]::IsNullOrWhiteSpace($Text)) {
        return "untitled-book"
    }

    $slug = $Text.ToLowerInvariant()
    $slug = $slug.Normalize([Text.NormalizationForm]::FormD)
    $slug = [regex]::Replace($slug, '\p{Mn}', '')
    $slug = $slug -replace '[^a-z0-9]+', '-'
    $slug = $slug.Trim('-')

    if ([string]::IsNullOrWhiteSpace($slug)) {
        return "untitled-book"
    }

    return $slug
}

function New-UniqueBookSlug {
    param(
        [string]$BaseSlug,
        [string]$BooksRoot
    )

    $slug = $BaseSlug
    $counter = 2

    while (Test-Path (Join-Path $BooksRoot $slug)) {
        $slug = "$BaseSlug-$counter"
        $counter++
    }

    return $slug
}

function Initialize-BookStructure {
    param([string]$BookRoot)

    $folders = @(
        $BookRoot,
        (Join-Path $BookRoot "source"),
        (Join-Path $BookRoot "analysis"),
        (Join-Path $BookRoot "sections"),
        (Join-Path $BookRoot "sections_clean"),
        (Join-Path $BookRoot "selection"),
        (Join-Path $BookRoot "corpus"),
        (Join-Path $BookRoot "converted"),
        (Join-Path $BookRoot "clean"),
        (Join-Path $BookRoot "chapters"),
        (Join-Path $BookRoot "chunks"),
        (Join-Path $BookRoot "notes"),
        (Join-Path $BookRoot "final")
    )

    foreach ($folder in $folders) {
        Ensure-Directory $folder
    }
}

function Invoke-EpubSearch {
    param(
        [Parameter(Mandatory = $true)]
        [string]$LibraryPath,

        [Parameter(Mandatory = $true)]
        [string]$ScriptPath
    )

    Write-Info "Abrindo busca interativa de EPUBs..."
    
    $tempSelectionFile = Join-Path $env:TEMP "book_pipeline_selected_epub.json"

    if (Test-Path $tempSelectionFile) {
        Remove-Item $tempSelectionFile -Force
    }

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $pythonCommand) {
        throw "Python nao encontrado no PATH."
    }

    $libraryFromUserEnv = [Environment]::GetEnvironmentVariable("EPUB_LIBRARY", "User")
    if ([string]::IsNullOrWhiteSpace($libraryFromUserEnv)) {
        $libraryFromUserEnv = $LibraryPath
    }

    $useExternalSelector = $env:BOOK_PIPELINE_EXTERNAL -eq "1"
    $pythonExitCode = 0

    if ($useExternalSelector) {
        Write-Warn "BOOK_PIPELINE_EXTERNAL=1 detectado. Abrindo seletor em nova janela interativa..."

        $escapedScript = $ScriptPath.Replace("'", "''")
        $escapedRoot = $libraryFromUserEnv.Replace("'", "''")
        $escapedSelection = $tempSelectionFile.Replace("'", "''")
        $commandLine = "python -u '$escapedScript' --root '$escapedRoot' --selection-output '$escapedSelection'"

        $hostPwsh = Get-Command pwsh -ErrorAction SilentlyContinue
        if ($null -ne $hostPwsh) {
            $selectorProcess = Start-Process -FilePath $hostPwsh.Source -ArgumentList @("-NoProfile", "-Command", $commandLine) -Wait -PassThru
        }
        else {
            $selectorProcess = Start-Process -FilePath "powershell" -ArgumentList @("-NoProfile", "-Command", $commandLine) -Wait -PassThru
        }

        $pythonExitCode = $selectorProcess.ExitCode
    }
    else {
        Write-Info "Rodando seletor no terminal atual (modo inline)."

        $inlineRoot = "`"$libraryFromUserEnv`""
        $inlineSelection = "`"$tempSelectionFile`""
        $inlineScript = "`"$ScriptPath`""

        $inlineProcess = Start-Process -FilePath $pythonCommand.Source -ArgumentList @(
            "-u",
            $inlineScript,
            "--root",
            $inlineRoot,
            "--selection-output",
            $inlineSelection
        ) -NoNewWindow -Wait -PassThru

        $pythonExitCode = $inlineProcess.ExitCode
    }

    if ($pythonExitCode -ne 0) {
        throw "Falha ao executar a busca interativa."
    }

    if (-not (Test-Path $tempSelectionFile)) {
        Write-Warn "Nenhum livro foi selecionado."
        return $null
    }

    $json = Get-Content -Path $tempSelectionFile -Raw -Encoding UTF8
    Remove-Item $tempSelectionFile -Force

    if ([string]::IsNullOrWhiteSpace($json)) {
        Write-Warn "Arquivo de seleção veio vazio."
        return $null
    }

    return $json | ConvertFrom-Json
}

function Invoke-PythonStep {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ScriptPath,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments,

        [Parameter(Mandatory = $true)]
        [string]$ErrorMessage
    )

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $pythonCommand) {
        throw "Python nao encontrado no PATH."
    }

    $stdoutPath = Join-Path $env:TEMP ("book-pipeline-" + [guid]::NewGuid().ToString() + ".out.log")
    $stderrPath = Join-Path $env:TEMP ("book-pipeline-" + [guid]::NewGuid().ToString() + ".err.log")

    try {
        $process = Start-Process -FilePath $pythonCommand.Source -ArgumentList (@($ScriptPath) + $Arguments) `
            -RedirectStandardOutput $stdoutPath `
            -RedirectStandardError $stderrPath `
            -NoNewWindow `
            -Wait `
            -PassThru

        $stdout = if (Test-Path $stdoutPath) { Get-Content -Path $stdoutPath -Raw -Encoding UTF8 } else { "" }
        $stderr = if (Test-Path $stderrPath) { Get-Content -Path $stderrPath -Raw -Encoding UTF8 } else { "" }

        if ($process.ExitCode -ne 0) {
            $details = @($stdout, $stderr) `
                | Where-Object { -not [string]::IsNullOrWhiteSpace($_) } `
                | ForEach-Object { $_.Trim() }

            if ($details.Count -gt 0) {
                throw "$ErrorMessage`n$($details -join [Environment]::NewLine)"
            }

            throw $ErrorMessage
        }

        return [pscustomobject]@{
            StdOut = $stdout
            StdErr = $stderr
        }
    }
    finally {
        if (Test-Path $stdoutPath) {
            Remove-Item $stdoutPath -Force -ErrorAction SilentlyContinue
        }

        if (Test-Path $stderrPath) {
            Remove-Item $stderrPath -Force -ErrorAction SilentlyContinue
        }
    }
}

function Save-BookMetadata {
    param(
        [string]$MetadataPath,
        [pscustomobject]$BookInfo,
        [string]$Slug
    )

    $payload = [pscustomobject]@{
        slug = $Slug
        title = $BookInfo.title
        author = $BookInfo.author
        original_path = $BookInfo.path
        original_filename = $BookInfo.filename
        imported_at = (Get-Date).ToString("s")
    }

    $payload | ConvertTo-Json -Depth 5 | Set-Content -Path $MetadataPath -Encoding UTF8
}

function Import-SelectedBook {
    param(
        [pscustomobject]$BookInfo
    )

    if ($null -eq $BookInfo -or [string]::IsNullOrWhiteSpace([string]$BookInfo.path)) {
        throw "Nenhum livro selecionado para importacao."
    }

    $booksRoot = Join-Path $PSScriptRoot "books"
    Ensure-Directory $booksRoot

    $baseSlug = Convert-ToSlug -Text $BookInfo.title
    $slug = New-UniqueBookSlug -BaseSlug $baseSlug -BooksRoot $booksRoot
    $bookRoot = Join-Path $booksRoot $slug

    Initialize-BookStructure -BookRoot $bookRoot

    $sourceDir = Join-Path $bookRoot "source"
    $targetEpub = Join-Path $sourceDir "book.epub"
    $metadataPath = Join-Path $bookRoot "book.json"

    Copy-Item -Path $BookInfo.path -Destination $targetEpub -Force
    Save-BookMetadata -MetadataPath $metadataPath -BookInfo $BookInfo -Slug $slug

    return [pscustomobject]@{
        slug = $slug
        root = $bookRoot
        epub = $targetEpub
        metadata = $metadataPath
    }
}

function Invoke-EpubAnalysis {
    param(
        [Parameter(Mandatory = $true)]
        [string]$AnalyzeScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputEpubPath,

        [Parameter(Mandatory = $true)]
        [string]$OutputAnalysisPath
    )

    $null = Invoke-PythonStep -ScriptPath $AnalyzeScriptPath -Arguments @(
        "--input",
        $InputEpubPath,
        "--output",
        $OutputAnalysisPath
    ) -ErrorMessage "Falha na analise estrutural do EPUB."

    if (-not (Test-Path $OutputAnalysisPath)) {
        throw "Arquivo de analise nao foi gerado: $OutputAnalysisPath"
    }
}

function Invoke-SectionExtraction {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ExtractScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputEpubPath,

        [Parameter(Mandatory = $true)]
        [string]$InputAnalysisPath,

        [Parameter(Mandatory = $true)]
        [string]$OutputSectionsDir
    )

    $null = Invoke-PythonStep -ScriptPath $ExtractScriptPath -Arguments @(
        "--epub",
        $InputEpubPath,
        "--analysis",
        $InputAnalysisPath,
        "--output-dir",
        $OutputSectionsDir
    ) -ErrorMessage "Falha na extracao de sections."

    if (-not (Test-Path $OutputSectionsDir)) {
        throw "Pasta de sections nao foi gerada: $OutputSectionsDir"
    }
}

function Invoke-SectionCleaning {
    param(
        [Parameter(Mandatory = $true)]
        [string]$CleanSectionsScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputSectionsDir,

        [Parameter(Mandatory = $true)]
        [string]$OutputSectionsCleanDir
    )

    $null = Invoke-PythonStep -ScriptPath $CleanSectionsScriptPath -Arguments @(
        "--input-dir",
        $InputSectionsDir,
        "--output-dir",
        $OutputSectionsCleanDir
    ) -ErrorMessage "Falha na limpeza das sections."

    if (-not (Test-Path $OutputSectionsCleanDir)) {
        throw "Pasta de sections limpas nao foi gerada: $OutputSectionsCleanDir"
    }
}

function Invoke-CorpusSelection {
    param(
        [Parameter(Mandatory = $true)]
        [string]$SelectScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputSectionsCleanDir,

        [Parameter(Mandatory = $true)]
        [string]$OutputSelectionDir,

        [Parameter(Mandatory = $true)]
        [string]$OutputCorpusDir,

        [string]$Profile = "study"
    )

    $null = Invoke-PythonStep -ScriptPath $SelectScriptPath -Arguments @(
        "--input-dir",
        $InputSectionsCleanDir,
        "--selection-dir",
        $OutputSelectionDir,
        "--corpus-dir",
        $OutputCorpusDir,
        "--profile",
        $Profile
    ) -ErrorMessage "Falha na selecao do corpus."

    $selectionManifest = Join-Path $OutputSelectionDir "corpus_selection.json"
    $selectionSummary = Join-Path $OutputSelectionDir "corpus_selection_summary.json"

    if (-not (Test-Path $selectionManifest)) {
        throw "Manifesto de selecao nao foi gerado: $selectionManifest"
    }

    if (-not (Test-Path $selectionSummary)) {
        throw "Resumo de selecao nao foi gerado: $selectionSummary"
    }

    if (-not (Test-Path $OutputCorpusDir)) {
        throw "Pasta de corpus nao foi gerada: $OutputCorpusDir"
    }
}

function Invoke-CorpusChunking {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ChunkScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputCorpusDir,

        [Parameter(Mandatory = $true)]
        [string]$OutputChunksDir,

        [int]$MaxChars = 4000,

        [int]$OverlapChars = 400
    )

    $null = Invoke-PythonStep -ScriptPath $ChunkScriptPath -Arguments @(
        "--input-dir",
        $InputCorpusDir,
        "--output-dir",
        $OutputChunksDir,
        "--max-chars",
        $MaxChars.ToString(),
        "--overlap-chars",
        $OverlapChars.ToString()
    ) -ErrorMessage "Falha na geracao de chunks do corpus."

    $chunksManifest = Join-Path $OutputChunksDir "chunks_manifest.json"
    $chunksSummary = Join-Path $OutputChunksDir "chunks_summary.json"

    if (-not (Test-Path $chunksManifest)) {
        throw "Manifesto de chunks nao foi gerado: $chunksManifest"
    }

    if (-not (Test-Path $chunksSummary)) {
        throw "Resumo de chunks nao foi gerado: $chunksSummary"
    }

    if (-not (Test-Path $OutputChunksDir)) {
        throw "Pasta de chunks nao foi gerada: $OutputChunksDir"
    }
}

function Invoke-EpubConversion {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ConvertScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputEpubPath,

        [Parameter(Mandatory = $true)]
        [string]$OutputTxtPath
    )

    $null = Invoke-PythonStep -ScriptPath $ConvertScriptPath -Arguments @(
        "--input",
        $InputEpubPath,
        "--output",
        $OutputTxtPath
    ) -ErrorMessage "Falha na conversao do EPUB para TXT."

    if (-not (Test-Path $OutputTxtPath)) {
        throw "Arquivo TXT nao foi gerado: $OutputTxtPath"
    }
}

function Invoke-TextCleaning {
    param(
        [Parameter(Mandatory = $true)]
        [string]$CleanScriptPath,

        [Parameter(Mandatory = $true)]
        [string]$InputTxtPath,

        [Parameter(Mandatory = $true)]
        [string]$OutputCleanPath
    )

    $null = Invoke-PythonStep -ScriptPath $CleanScriptPath -Arguments @(
        "--input",
        $InputTxtPath,
        "--output",
        $OutputCleanPath
    ) -ErrorMessage "Falha na limpeza do TXT."

    if (-not (Test-Path $OutputCleanPath)) {
        throw "Arquivo limpo nao foi gerado: $OutputCleanPath"
    }
}

function Main {
    Clear-PipelineProgress
    Write-Host "=== Book Pipeline ===" -ForegroundColor White
    Write-Host ""

    $importResult = $null

    try {
        $epubLibrary = Ensure-EpubLibrary
        $env:EPUB_LIBRARY = $epubLibrary
        $listScript = Ensure-ToolsScript
        $convertScript = Get-ConvertScriptPath
        $cleanScript = Get-CleanTextScriptPath
        $analyzeScript = Get-AnalyzeEpubScriptPath
        $extractSectionsScript = Get-ExtractSectionsScriptPath
        $cleanSectionsScript = Get-CleanSectionsScriptPath
        $selectSectionsScript = Get-SelectSectionsScriptPath
        $chunkCorpusScript = Get-ChunkCorpusScriptPath

        Write-Info "Biblioteca EPUB: $epubLibrary"

        $selectedBook = Invoke-EpubSearch -LibraryPath $epubLibrary -ScriptPath $listScript

        if ($null -eq $selectedBook -or [string]::IsNullOrWhiteSpace([string]$selectedBook.path)) {
            Write-Warn "Fluxo encerrado sem importacao."
            return
        }

        $totalSteps = 8

        Set-PipelineProgressStep -CurrentStep 1 -TotalSteps $totalSteps -Status "Importando livro selecionado"
        $importResult = Import-SelectedBook -BookInfo $selectedBook

        $analysisPath = Join-Path (Join-Path $importResult.root "analysis") "epub_structure.json"
        Set-PipelineProgressStep -CurrentStep 2 -TotalSteps $totalSteps -Status "Analisando estrutura do EPUB"
        Invoke-EpubAnalysis -AnalyzeScriptPath $analyzeScript -InputEpubPath $importResult.epub -OutputAnalysisPath $analysisPath

        $sectionsDir = Join-Path $importResult.root "sections"
        Set-PipelineProgressStep -CurrentStep 3 -TotalSteps $totalSteps -Status "Extraindo sections"
        Invoke-SectionExtraction -ExtractScriptPath $extractSectionsScript -InputEpubPath $importResult.epub -InputAnalysisPath $analysisPath -OutputSectionsDir $sectionsDir

        $sectionsCleanDir = Join-Path $importResult.root "sections_clean"
        Set-PipelineProgressStep -CurrentStep 4 -TotalSteps $totalSteps -Status "Limpando sections"
        Invoke-SectionCleaning -CleanSectionsScriptPath $cleanSectionsScript -InputSectionsDir $sectionsDir -OutputSectionsCleanDir $sectionsCleanDir

        $selectionDir = Join-Path $importResult.root "selection"
        $corpusDir = Join-Path $importResult.root "corpus"
        Set-PipelineProgressStep -CurrentStep 5 -TotalSteps $totalSteps -Status "Selecionando corpus"
        Invoke-CorpusSelection -SelectScriptPath $selectSectionsScript -InputSectionsCleanDir $sectionsCleanDir -OutputSelectionDir $selectionDir -OutputCorpusDir $corpusDir -Profile "study"

        $chunksDir = Join-Path $importResult.root "chunks"
        Set-PipelineProgressStep -CurrentStep 6 -TotalSteps $totalSteps -Status "Gerando chunks do corpus"
        Invoke-CorpusChunking -ChunkScriptPath $chunkCorpusScript -InputCorpusDir $corpusDir -OutputChunksDir $chunksDir -MaxChars 4000 -OverlapChars 400

        $outputTxtPath = Join-Path (Join-Path $importResult.root "converted") "book.txt"
        Set-PipelineProgressStep -CurrentStep 7 -TotalSteps $totalSteps -Status "Convertendo EPUB para TXT"
        Invoke-EpubConversion -ConvertScriptPath $convertScript -InputEpubPath $importResult.epub -OutputTxtPath $outputTxtPath

        $outputCleanPath = Join-Path (Join-Path $importResult.root "clean") "book_clean.txt"
        Set-PipelineProgressStep -CurrentStep 8 -TotalSteps $totalSteps -Status "Limpando TXT convertido"
        Invoke-TextCleaning -CleanScriptPath $cleanScript -InputTxtPath $outputTxtPath -OutputCleanPath $outputCleanPath

        Complete-PipelineProgress

        Write-Host ""
        Write-Ok "Pipeline concluido."
        Write-Host ""
        Write-Host "Slug: $($importResult.slug)" -ForegroundColor DarkGray
        Write-Host "Projeto: $($importResult.root)" -ForegroundColor DarkGray
        Write-Host "Corpus: $corpusDir" -ForegroundColor DarkGray
        Write-Host "Chunks: $chunksDir" -ForegroundColor DarkGray
        Write-Host "TXT limpo: $outputCleanPath" -ForegroundColor DarkGray
    }
    catch {
        Break-PipelineProgressLine

        $bookRootForLog = $null
        $slugForLog = $null
        if ($null -ne $importResult) {
            $bookRootForLog = $importResult.root
            $slugForLog = $importResult.slug
        }

        $logPath = Save-PipelineErrorLog -ErrorRecord $_ -BookRoot $bookRootForLog -Slug $slugForLog
        Write-Warn "Falha no pipeline. Log salvo em: $logPath"
        throw
    }
}

Main