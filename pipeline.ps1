$ErrorActionPreference = "Stop"

function Write-Info {
    param([string]$Message)
    Write-Host "[INFO] $Message" -ForegroundColor Cyan
}

function Write-Ok {
    param([string]$Message)
    Write-Host "[OK]   $Message" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Message)
    Write-Host "[WARN] $Message" -ForegroundColor Yellow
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

function Ensure-Directory {
    param([string]$Path)

    if (-not (Test-Path $Path)) {
        New-Item -ItemType Directory -Path $Path | Out-Null
        Write-Ok "Pasta criada: $Path"
    }
    else {
        Write-Info "Pasta ja existe: $Path"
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
    Write-Info "Script Python: $ScriptPath"
    Write-Info "Biblioteca: $LibraryPath"
    Write-Host ""
    Write-Host ""
    Write-Info "Path temporario: $env:TEMP"
    
    $tempSelectionFile = Join-Path $env:TEMP "book_pipeline_selected_epub.json"
    Write-Host "Livro Selecionado: $tempSelectionFile"

    if (Test-Path $tempSelectionFile) {
        Remove-Item $tempSelectionFile -Force
    }
    Write-Info "Passou aqui!"

    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($null -eq $pythonCommand) {
        throw "Python nao encontrado no PATH."
    }

    $libraryFromUserEnv = [Environment]::GetEnvironmentVariable("EPUB_LIBRARY", "User")
    if ([string]::IsNullOrWhiteSpace($libraryFromUserEnv)) {
        $libraryFromUserEnv = $LibraryPath
    }

    Write-Info "Busca em andamento. Esta etapa e interativa (digite o termo e selecione um livro)."
    Write-Info "Executando via: python -u"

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

    Write-Info "Python retornou ao PowerShell."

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
    Write-Ok "Metadados salvos em: $MetadataPath"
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

    Write-Info "Slug do projeto: $slug"

    Initialize-BookStructure -BookRoot $bookRoot

    $sourceDir = Join-Path $bookRoot "source"
    $targetEpub = Join-Path $sourceDir "book.epub"
    $metadataPath = Join-Path $bookRoot "book.json"

    Copy-Item -Path $BookInfo.path -Destination $targetEpub -Force
    Write-Ok "EPUB copiado para: $targetEpub"

    Save-BookMetadata -MetadataPath $metadataPath -BookInfo $BookInfo -Slug $slug

    Write-Host ""
    Write-Ok "Livro importado com sucesso."
    Write-Info "Pasta do projeto: $bookRoot"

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

    Write-Host ""
    Write-Info "Iniciando analise estrutural do EPUB..."
    Write-Info "Entrada: $InputEpubPath"
    Write-Info "Saida: $OutputAnalysisPath"

    & python $AnalyzeScriptPath --input $InputEpubPath --output $OutputAnalysisPath

    if ($LASTEXITCODE -ne 0) {
        throw "Falha na analise estrutural do EPUB."
    }

    if (-not (Test-Path $OutputAnalysisPath)) {
        throw "Arquivo de analise nao foi gerado: $OutputAnalysisPath"
    }

    Write-Ok "Analise estrutural concluida: $OutputAnalysisPath"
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

    Write-Host ""
    Write-Info "Extraindo sections do EPUB..."
    Write-Info "EPUB: $InputEpubPath"
    Write-Info "Analise: $InputAnalysisPath"
    Write-Info "Saida: $OutputSectionsDir"

    & python $ExtractScriptPath --epub $InputEpubPath --analysis $InputAnalysisPath --output-dir $OutputSectionsDir

    if ($LASTEXITCODE -ne 0) {
        throw "Falha na extracao de sections."
    }

    if (-not (Test-Path $OutputSectionsDir)) {
        throw "Pasta de sections nao foi gerada: $OutputSectionsDir"
    }

    Write-Ok "Extracao de sections concluida: $OutputSectionsDir"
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

    Write-Host ""
    Write-Info "Limpando sections..."
    Write-Info "Entrada: $InputSectionsDir"
    Write-Info "Saida: $OutputSectionsCleanDir"

    & python $CleanSectionsScriptPath --input-dir $InputSectionsDir --output-dir $OutputSectionsCleanDir

    if ($LASTEXITCODE -ne 0) {
        throw "Falha na limpeza das sections."
    }

    if (-not (Test-Path $OutputSectionsCleanDir)) {
        throw "Pasta de sections limpas nao foi gerada: $OutputSectionsCleanDir"
    }

    Write-Ok "Limpeza de sections concluida: $OutputSectionsCleanDir"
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

    Write-Host ""
    Write-Info "Iniciando conversao do EPUB para TXT..."
    Write-Info "Entrada: $InputEpubPath"
    Write-Info "Saida: $OutputTxtPath"

    & python $ConvertScriptPath --input $InputEpubPath --output $OutputTxtPath

    if ($LASTEXITCODE -ne 0) {
        throw "Falha na conversao do EPUB para TXT."
    }

    if (-not (Test-Path $OutputTxtPath)) {
        throw "Arquivo TXT nao foi gerado: $OutputTxtPath"
    }

    Write-Ok "Conversao concluida: $OutputTxtPath"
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

    Write-Host ""
    Write-Info "Iniciando limpeza do TXT..."
    Write-Info "Entrada: $InputTxtPath"
    Write-Info "Saida: $OutputCleanPath"

    & python $CleanScriptPath --input $InputTxtPath --output $OutputCleanPath

    if ($LASTEXITCODE -ne 0) {
        throw "Falha na limpeza do TXT."
    }

    if (-not (Test-Path $OutputCleanPath)) {
        throw "Arquivo limpo nao foi gerado: $OutputCleanPath"
    }

    Write-Ok "Limpeza concluida: $OutputCleanPath"
}

function Update-PipelineProgress {
    param(
        [Parameter(Mandatory = $true)]
        [int]$CurrentStep,

        [Parameter(Mandatory = $true)]
        [int]$TotalSteps,

        [Parameter(Mandatory = $true)]
        [string]$Status
    )

    $percent = [int](($CurrentStep / $TotalSteps) * 100)

    Write-Progress `
        -Activity "Book Pipeline" `
        -Status $Status `
        -PercentComplete $percent
}

function Main {
    Write-Host ""
    Write-Host "=== Book Pipeline ===" -ForegroundColor White
    Write-Host ""

    $epubLibrary = Ensure-EpubLibrary
    $env:EPUB_LIBRARY = $epubLibrary
    $listScript = Ensure-ToolsScript
    $convertScript = Get-ConvertScriptPath
    $cleanScript = Get-CleanTextScriptPath
    $analyzeScript = Get-AnalyzeEpubScriptPath
    $extractSectionsScript = Get-ExtractSectionsScriptPath
    $cleanSectionsScript = Get-CleanSectionsScriptPath

    Write-Host ""
    Write-Info "Biblioteca EPUB atual: $epubLibrary"
    Write-Host ""

    $selectedBook = Invoke-EpubSearch -LibraryPath $epubLibrary -ScriptPath $listScript

    if ($null -eq $selectedBook -or [string]::IsNullOrWhiteSpace([string]$selectedBook.path)) {
        Write-Warn "Fluxo encerrado sem importacao."
        return
    }

    $totalSteps = 6

    Update-PipelineProgress -CurrentStep 1 -TotalSteps $totalSteps -Status "Importando livro selecionado"
    $importResult = Import-SelectedBook -BookInfo $selectedBook

    $analysisPath = Join-Path (Join-Path $importResult.root "analysis") "epub_structure.json"
    Update-PipelineProgress -CurrentStep 2 -TotalSteps $totalSteps -Status "Analisando estrutura do EPUB"
    Invoke-EpubAnalysis -AnalyzeScriptPath $analyzeScript -InputEpubPath $importResult.epub -OutputAnalysisPath $analysisPath

    $sectionsDir = Join-Path $importResult.root "sections"
    Update-PipelineProgress -CurrentStep 3 -TotalSteps $totalSteps -Status "Extraindo sections"
    Invoke-SectionExtraction -ExtractScriptPath $extractSectionsScript -InputEpubPath $importResult.epub -InputAnalysisPath $analysisPath -OutputSectionsDir $sectionsDir

    $sectionsCleanDir = Join-Path $importResult.root "sections_clean"
    Update-PipelineProgress -CurrentStep 4 -TotalSteps $totalSteps -Status "Limpando sections"
    Invoke-SectionCleaning -CleanSectionsScriptPath $cleanSectionsScript -InputSectionsDir $sectionsDir -OutputSectionsCleanDir $sectionsCleanDir

    $outputTxtPath = Join-Path (Join-Path $importResult.root "converted") "book.txt"
    Update-PipelineProgress -CurrentStep 5 -TotalSteps $totalSteps -Status "Convertendo EPUB para TXT"
    Invoke-EpubConversion -ConvertScriptPath $convertScript -InputEpubPath $importResult.epub -OutputTxtPath $outputTxtPath

    $outputCleanPath = Join-Path (Join-Path $importResult.root "clean") "book_clean.txt"
    Update-PipelineProgress -CurrentStep 6 -TotalSteps $totalSteps -Status "Limpando TXT convertido"
    Invoke-TextCleaning -CleanScriptPath $cleanScript -InputTxtPath $outputTxtPath -OutputCleanPath $outputCleanPath

    Write-Progress -Activity "Book Pipeline" -Completed

    Write-Host ""
    Write-Ok "Etapa atual concluida."
    Write-Info "Slug: $($importResult.slug)"
    Write-Info "Arquivo EPUB local: $($importResult.epub)"
    Write-Info "Analise EPUB: $analysisPath"
    Write-Info "Sections: $sectionsDir"
    Write-Info "Sections limpas: $sectionsCleanDir"
    Write-Info "Arquivo TXT convertido: $outputTxtPath"
    Write-Info "Arquivo TXT limpo: $outputCleanPath"
}

Main