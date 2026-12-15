param(
  [string]$Jdk=$env:JAVA_HOME,
  [string]$Tools="$env:ANDROID_HOME\build-tools\35.0.0",
  [string]$Platform="$env:ANDROID_HOME\platforms\android-35",
  [string]$KeyStore="$env:USERPROFILE\.android\garden-debug.jks"
)
$ErrorActionPreference = 'Stop'
$repo=Split-Path -Parent $PSScriptRoot
$assets=Join-Path $repo 'src\garden'
$dist=Join-Path $repo 'dist'
$build=Join-Path ([IO.Path]::GetTempPath()) ("petandroid-"+[Guid]::NewGuid().ToString('N'))
$jar=Join-Path $Platform 'android.jar'
$env:JAVA_HOME=$Jdk
$env:PATH="$Jdk\bin;$Tools;$env:PATH"
function Invoke-BuildStep {
    param([string]$Tool,[string[]]$Params)
    & $Tool @Params
    if($LASTEXITCODE -ne 0){throw "$Tool failed ($LASTEXITCODE)"}
}
foreach($folder in @($build,"$build\classes",$dist,(Split-Path -Parent $KeyStore))){
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
}
Copy-Item -LiteralPath "$PSScriptRoot\res" -Destination $build -Recurse
Copy-Item -LiteralPath "$PSScriptRoot\AndroidManifest.xml" -Destination $build
Copy-Item -LiteralPath $assets -Destination "$build\assets" -Recurse
Copy-Item -LiteralPath $jar -Destination $build
$jar="android.jar"
Push-Location $build
try {
    Invoke-BuildStep "$Tools\aapt2.exe" @('compile','--dir','res','-o','compiled.zip')
    Invoke-BuildStep "$Tools\aapt2.exe" @('link','-o','unsigned.apk','-I',$jar,'--manifest','AndroidManifest.xml','-A','assets','compiled.zip')
    Invoke-BuildStep "$Jdk\bin\javac.exe" @('-encoding','UTF-8','--release','8','-classpath',$jar,'-d','classes',"$PSScriptRoot\GardenActivity.java","$PSScriptRoot\PetOverlay.java","$PSScriptRoot\PetRelay.java")
    Invoke-BuildStep "$Jdk\bin\jar.exe" @('cf','classes.jar','-C','classes','.')
    Invoke-BuildStep "$Jdk\bin\java.exe" @('-cp',"$Tools\lib\d8.jar",'com.android.tools.r8.D8','--release','--min-api','26','--lib',$jar,'--output','.','classes.jar')
    Invoke-BuildStep "$Tools\aapt.exe" @('add','unsigned.apk','classes.dex')
    Invoke-BuildStep "$Tools\zipalign.exe" @('-f','4','unsigned.apk','aligned.apk')
    if(!(Test-Path -LiteralPath $KeyStore)){
        Invoke-BuildStep "$Jdk\bin\keytool.exe" @('-genkeypair','-keystore',$KeyStore,'-storepass','android','-keypass','android','-alias','garden','-keyalg','RSA','-keysize','2048','-validity','10000','-dname','CN=Garden Local Debug')
    }
    $signer="$Tools\lib\apksigner.jar"
    Invoke-BuildStep "$Jdk\bin\java.exe" @('-jar',$signer,'sign','--ks',$KeyStore,'--ks-pass','pass:android','--out','Garden.apk','aligned.apk')
    Invoke-BuildStep "$Jdk\bin\java.exe" @('-jar',$signer,'verify','--verbose','Garden.apk')
    Copy-Item -LiteralPath 'Garden.apk' -Destination $dist -Force
    Write-Output "$dist\Garden.apk"
} finally {Pop-Location}
