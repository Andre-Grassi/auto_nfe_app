// Lançador da CLI (autonfe.exe) no app instalado.
//
// O app do Flet já traz o Python 3.12 como DLL, mas sem python.exe. Este
// programa carrega essa DLL e roda cli\app\autonfe.py, em vez de o instalador
// levar um segundo Python. Fica em {app}\cli, e só essa pasta vai para o PATH:
// assim as DLLs do app não aparecem para outros programas.
//
// Compilado por build_cli.ps1 com o compilador C# que já vem no Windows.
using System;
using System.IO;
using System.Runtime.InteropServices;

static class Launcher
{
    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr LoadLibraryEx(string path, IntPtr reserved, uint flags);

    [DllImport("kernel32", CharSet = CharSet.Ansi)]
    static extern IntPtr GetProcAddress(IntPtr module, string name);

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int PyMain(int argc, IntPtr argv);

    const uint LOAD_WITH_ALTERED_SEARCH_PATH = 8;

    static int Main(string[] args)
    {
        string cli = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string root = Path.GetDirectoryName(cli);
        string app = Path.Combine(cli, "app");

        // Só o Python do app: ignora o que o usuário tiver instalado
        foreach (string name in new[] { "PYTHONSTARTUP", "PYTHONINSPECT", "PYTHONOPTIMIZE", "PYTHONWARNINGS", "PYTHONVERBOSE", "PYTHONDEBUG" })
            Environment.SetEnvironmentVariable(name, null);
        Environment.SetEnvironmentVariable("PYTHONHOME", root);
        Environment.SetEnvironmentVariable("PYTHONPATH", app + ";" + Path.Combine(root, "site-packages"));
        Environment.SetEnvironmentVariable("PYTHONUTF8", "1");
        Environment.SetEnvironmentVariable("PYTHONNOUSERSITE", "1");
        Environment.SetEnvironmentVariable("PYTHONDONTWRITEBYTECODE", "1");
        Environment.SetEnvironmentVariable("PATH", root + ";" + Path.Combine(root, "DLLs") + ";" + Environment.GetEnvironmentVariable("PATH"));

        IntPtr python = LoadLibraryEx(Path.Combine(root, "python312.dll"), IntPtr.Zero, LOAD_WITH_ALTERED_SEARCH_PATH);
        IntPtr entry = python == IntPtr.Zero ? IntPtr.Zero : GetProcAddress(python, "Py_Main");
        if (entry == IntPtr.Zero)
        {
            // Mesmo formato de erro da CLI, só com ASCII
            Console.Out.WriteLine("{\"ok\": false, \"comando\": \"autonfe\", \"dados\": null, \"erro\": {\"codigo\": \"instalacao_danificada\", " +
                "\"mensagem\": \"O Python do app nao foi encontrado (erro " + Marshal.GetLastWin32Error() + ").\", " +
                "\"o_que_fazer\": \"Peca ao usuario para reinstalar o Auto NFe.\"}}");
            return 1;
        }

        string[] all = new string[args.Length + 2];
        all[0] = "autonfe";
        all[1] = Path.Combine(app, "autonfe.py");
        args.CopyTo(all, 2);
        IntPtr argv = Marshal.AllocHGlobal(IntPtr.Size * (all.Length + 1));
        for (int i = 0; i < all.Length; i++)
            Marshal.WriteIntPtr(argv, i * IntPtr.Size, Marshal.StringToHGlobalUni(all[i]));
        Marshal.WriteIntPtr(argv, all.Length * IntPtr.Size, IntPtr.Zero);

        PyMain main = (PyMain)Marshal.GetDelegateForFunctionPointer(entry, typeof(PyMain));
        return main(all.Length, argv);
    }
}
