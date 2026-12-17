$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$project = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$config = Get-Content -Raw -Encoding UTF8 (Join-Path $project 'config/server.json') | ConvertFrom-Json
$target = Join-Path $project 'graphics/export/channel-intros'
New-Item -ItemType Directory -Path $target -Force | Out-Null

$themes = @{
    'start-here' = @('#DDF4FF','#1462AC','welcome'); 'announcements' = @('#FFF1D0','#A45422','excited')
    'community' = @('#DFF6F3','#176D75','joy'); 'esports-lounge' = @('#DCF4EB','#146E63','curious')
    'games' = @('#E5E6FF','#5346A2','determined'); 'competitive-esports' = @('#172E4B','#89C9FF','determined')
    'overwatch-team' = @('#172E4B','#FFAB5D','determined'); 'valorant-team' = @('#172E4B','#FF8B9E','determined')
    'marvel-rivals-team' = @('#172E4B','#F5E878','determined'); 'broadcast-and-media' = @('#F3E6FF','#7646A9','celebrate')
    'play-together' = @('#E4EBFF','#435BA7','joy'); 'community-activities' = @('#FFE8EE','#A23F69','surprise')
    'support' = @('#E3F2FF','#2C65A6','grateful'); 'officers-and-staff' = @('#172E4B','#91DBEC','determined')
    'club-collaboration' = @('#DDF6EE','#287462','grateful'); 'esports-staff-category' = @('#172E4B','#80D8C6','curious')
    'media-making' = @('#F3E6FF','#6E51A2','excited'); 'archive' = @('#E9EEF5','#526984','tired')
}
$headings = @{
    'faq' = 'FAQ'; 'join-the-club' = 'Join the Club'; 'meet-the-crew' = 'Meet the Crew'; 'looking-for-group' = 'Looking for Group';
    'lounge-updates' = 'Lounge Info'; 'esports-servers' = 'Team Servers'; 'media-and-memes' = 'Media & Memes';
    'esports-staff' = 'Esports Staff'; 'lounge-information' = 'Lounge Archive'
}
$art = @{
    'overwatch-team' = 'emojis/game_overwatch.png'; 'valorant-team' = 'emojis/game_valorant.png';
    'marvel-rivals-team' = 'emojis/game_marvel_rivals.png'
}
$variants = @{
    'rules' = 'determined'; 'introductions' = 'welcome'; 'media-and-memes' = 'confused'; 'game-night-chat' = 'celebrate';
    'study-and-chill' = 'tired'; 'watch-party' = 'excited'; 'trivia' = 'curious'; 'suggestions' = 'curious';
    'report-a-problem' = 'determined'; 'staff-meetings' = 'curious'; 'club-photos' = 'joy'; 'moderation-alerts' = 'determined'
}

function New-Brush([string]$Hex) {
    return [System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml($Hex))
}

function Add-Title($Canvas, $Text, $X, $Y, $MaxWidth, $Brush) {
    $size = 75
    do {
        $font = [System.Drawing.Font]::new('Segoe UI', $size, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
        if ($Canvas.MeasureString($Text, $font).Width -le $MaxWidth) { break }
        $font.Dispose()
        $size -= 2
    } while ($size -gt 20)
    $Canvas.DrawString($Text, $font, $Brush, [float]$X, [float]$Y)
    $font.Dispose()
}

$rendered = 0
foreach ($category in $config.categories) {
    $theme = $themes[$category.key]
    if (!$theme) { throw "Add a color theme for $($category.name)." }
    $background, $accent, $emotion = $theme
    $dark = $background -eq '#172E4B'
    $ink = if ($dark) { '#F0F9FF' } else { '#101F35' }
    $panel = if ($dark) { '#223F60' } else { '#FFFFFF' }
    foreach ($channel in $category.channels) {
        $key = $channel.key
        $title = $headings[$key]
        if (!$title) {
            $title = [System.Globalization.CultureInfo]::InvariantCulture.TextInfo.ToTitleCase($channel.name.Replace('-', ' '))
            $title = $title.Replace('Valorant', 'VALORANT')
        }
        $bitmap = [System.Drawing.Bitmap]::new(960, 480)
        $g = [System.Drawing.Graphics]::FromImage($bitmap)
        $brushes = @((New-Brush $ink), (New-Brush $accent), (New-Brush $panel))
        $pen = [System.Drawing.Pen]::new($brushes[1].Color, 3)
        $source = $null
        $small = $null
        try {
            $g.SmoothingMode = 'AntiAlias'
            $g.InterpolationMode = 'HighQualityBicubic'
            $g.TextRenderingHint = 'AntiAliasGridFit'
            $g.Clear([System.Drawing.ColorTranslator]::FromHtml($background))
            $g.DrawRectangle($pen, 28, 28, 902, 422)
            $g.FillEllipse($brushes[2], 565, 83, 297, 309)
            $g.DrawEllipse($pen, 578, 97, 268, 280)
            $g.DrawEllipse($pen, 847, 122, 10, 10)
            $g.DrawEllipse($pen, 553, 339, 18, 18)
            $g.FillPolygon($brushes[1], [System.Drawing.Point[]]@(
                [System.Drawing.Point]::new(849, 310), [System.Drawing.Point]::new(859, 332),
                [System.Drawing.Point]::new(880, 342), [System.Drawing.Point]::new(859, 352),
                [System.Drawing.Point]::new(849, 374), [System.Drawing.Point]::new(839, 352),
                [System.Drawing.Point]::new(818, 342), [System.Drawing.Point]::new(839, 332)))
            $small = [System.Drawing.Font]::new('Segoe UI Semibold', 24, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
            $g.DrawString($category.name.ToUpperInvariant(), $small, $brushes[1], [float]69, [float]105)
            $words = $title.Split(' ')
            if ($title.Length -gt 16 -and $words.Count -gt 1) {
                $split = [int][Math]::Ceiling($words.Count / 2.0)
                $lines = @(($words[0..($split - 1)] -join ' '), ($words[$split..($words.Count - 1)] -join ' '))
            } else { $lines = @($title) }
            for ($i = 0; $i -lt $lines.Count; $i++) {
                Add-Title $g $lines[$i] 60 (170 + 68 * $i) 480 $brushes[0]
            }
            $g.FillEllipse($brushes[1], 73, 341, 11, 11)
            $g.DrawLine($pen, 94, 346, 160, 346)
            $graphic = $art[$category.key]
            if (!$graphic) {
                $pose = if ($variants[$key]) { $variants[$key] } else { $emotion }
                $graphic = "stickers/dolphin_$pose.png"
                if (!(Test-Path -LiteralPath (Join-Path $project $graphic))) { $graphic = "emojis/dolphin_$pose.png" }
            }
            $source = [System.Drawing.Image]::FromFile((Join-Path $project $graphic))
            $edge = if ($art[$category.key]) { 228 } else { 290 }
            $g.DrawImage($source, [int](713 - $edge / 2), [int](236 - $edge / 2), $edge, $edge)
            $bitmap.Save((Join-Path $target "$key.png"), [System.Drawing.Imaging.ImageFormat]::Png)
            $rendered++
        } finally {
            if ($source) { $source.Dispose() }
            if ($small) { $small.Dispose() }
            $pen.Dispose()
            foreach ($brush in $brushes) { $brush.Dispose() }
            $g.Dispose()
            $bitmap.Dispose()
        }
    }
}
Write-Output "Rendered $rendered illustrated channel introductions."
