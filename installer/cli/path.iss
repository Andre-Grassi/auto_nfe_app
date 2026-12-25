// Põe e tira {app}\cli do PATH, sem mexer no resto dele.
#ifndef EnvUserKey
  #define EnvUserKey "Environment"
#endif

function EnvRoot: Integer;
begin
  if IsAdminInstallMode then Result := HKEY_LOCAL_MACHINE else Result := HKEY_CURRENT_USER;
end;

function EnvKey: string;
begin
  if IsAdminInstallMode then
    Result := 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'
  else
    Result := '{#EnvUserKey}';
end;

// Remove a pasta de uma lista separada por ";", mantendo a ordem dos demais
function WithoutDir(Paths, Dir: string): string;
var
  Item: string;
  P: Integer;
begin
  Result := '';
  while Paths <> '' do
  begin
    P := Pos(';', Paths);
    if P = 0 then P := Length(Paths) + 1;
    Item := Copy(Paths, 1, P - 1);
    Delete(Paths, 1, P);
    if (Item <> '') and (CompareText(RemoveBackslash(Item), RemoveBackslash(Dir)) <> 0) then
    begin
      if Result <> '' then Result := Result + ';';
      Result := Result + Item;
    end;
  end;
end;

procedure SetCliInPath(Add: Boolean);
var
  Old, New: string;
begin
  // Existe mas não deu para ler: não arrisca trocar o PATH da pessoa
  if not RegQueryStringValue(EnvRoot, EnvKey, 'Path', Old) then
  begin
    if RegValueExists(EnvRoot, EnvKey, 'Path') then exit;
    Old := '';
  end;
  New := Old;
  if Pos(';' + Lowercase(ExpandConstant('{app}\cli')) + ';', ';' + Lowercase(Old) + ';') > 0 then
  begin
    if Add then exit;
    New := WithoutDir(Old, ExpandConstant('{app}\cli'));
  end
  else if Add then
  begin
    if (New <> '') and (New[Length(New)] <> ';') then New := New + ';';
    New := New + ExpandConstant('{app}\cli');
  end;
  if New <> Old then
    RegWriteExpandStringValue(EnvRoot, EnvKey, 'Path', New);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // Reinstalar com a opção desmarcada também tira do PATH
  if CurStep = ssPostInstall then SetCliInPath(WizardIsTaskSelected('cli'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then SetCliInPath(False);
end;
