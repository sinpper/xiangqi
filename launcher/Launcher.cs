using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace XiangqiLauncher
{
    internal static class Program
    {
        private const string Version = "1.0.0";

        [DllImport("kernel32.dll")]
        private static extern IntPtr GetConsoleWindow();

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool DeleteFile(string name);

        private static readonly string LogPath =
            Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "launcher.log");

        private static void Log(string message)
        {
            try
            {
                File.AppendAllText(LogPath, DateTime.Now.ToString("HH:mm:ss.fff") + " " + message + "\r\n");
                Console.WriteLine(message);
            }
            catch { }
        }

        [STAThread]
        private static void Main()
        {
            IntPtr console = GetConsoleWindow();
            if (console != IntPtr.Zero)
            {
                ShowWindow(console, 0);
            }
            Log("start");
            string portableRoot = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Xiangqi_runtime");
            string root;
            try
            {
                Directory.CreateDirectory(portableRoot);
                root = portableRoot;
            }
            catch
            {
                root = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Xiangqi", Version);
            }
            string runtime = Path.Combine(root, "app");
            string marker = Path.Combine(root, ".ready");
            string appExe = FindAppExe(runtime);
            Log("root=" + root);

            Form splash = null;
            Label splashLabel = null;
            if (!File.Exists(marker) || appExe == null)
            {
                splash = new Form
                {
                    Text = "中国象棋",
                    Width = 420,
                    Height = 132,
                    StartPosition = FormStartPosition.CenterScreen,
                    FormBorderStyle = FormBorderStyle.FixedDialog,
                    MaximizeBox = false,
                    MinimizeBox = false,
                    TopMost = true,
                    BackColor = System.Drawing.Color.White
                };
                splashLabel = new Label
                {
                    Text = "首次启动，正在准备运行环境…",
                    Dock = DockStyle.Fill,
                    TextAlign = System.Drawing.ContentAlignment.MiddleCenter,
                    Font = new System.Drawing.Font("Microsoft YaHei UI", 10F)
                };
                splash.Controls.Add(splashLabel);
                splash.Show();
                splash.Refresh();
                Application.DoEvents();
            }

            using (var mutex = new Mutex(false, "Xiangqi.SingleFile.Launcher"))
            {
                bool locked = false;
                try
                {
                    try
                    {
                        locked = mutex.WaitOne(TimeSpan.FromSeconds(90));
                    }
                    catch (AbandonedMutexException)
                    {
                        locked = true;
                    }

                    if (!File.Exists(marker) || appExe == null)
                    {
                        Log("prepare");
                        Prepare(runtime, marker, count =>
                        {
                            if (splashLabel == null)
                            {
                                return;
                            }
                            splashLabel.Text = "首次启动，正在准备运行环境…\r\n已解压 " + count + " 个文件";
                            splashLabel.Refresh();
                            Application.DoEvents();
                        });
                    }
                    appExe = FindAppExe(runtime);
                    if (appExe == null)
                    {
                        throw new FileNotFoundException("解压完成但未找到中国象棋主程序。", runtime);
                    }
                    if (splash != null)
                    {
                        splash.Close();
                        splash = null;
                    }
                    Log("launch " + appExe);

                    Process app = Process.Start(new ProcessStartInfo
                    {
                        FileName = appExe,
                        WorkingDirectory = runtime,
                        UseShellExecute = false
                    });
                    if (app != null)
                    {
                        app.WaitForExit();
                    }
                }
                catch (Exception ex)
                {
                    Log("ERROR " + ex);
                    if (splash != null)
                    {
                        splash.Close();
                        splash = null;
                    }
                    MessageBox.Show(
                        "中国象棋启动失败：\r\n\r\n" + ex.Message,
                        "中国象棋",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error);
                }
                finally
                {
                    if (splash != null)
                    {
                        splash.Close();
                    }
                    if (locked)
                    {
                        mutex.ReleaseMutex();
                    }
                }
            }
        }

        private static string FindAppExe(string runtime)
        {
            foreach (var name in new[] { "Xiangqi.exe", "Xiangqi-Windows-x64.exe" })
            {
                var candidate = Path.Combine(runtime, name);
                if (File.Exists(candidate))
                {
                    return candidate;
                }
            }
            return null;
        }

        private static void Prepare(string runtime, string marker, Action<int> progress)
        {
            Log("prepare dir=" + runtime);
            if (Directory.Exists(runtime))
            {
                try { Directory.Delete(runtime, true); }
                catch { }
            }

            Directory.CreateDirectory(runtime);

            string zip = Path.Combine(Path.GetTempPath(), "xiangqi-" + Guid.NewGuid().ToString("N") + ".zip");
            try
            {
                using (Stream resource = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
                {
                    Log("resource=" + (resource == null ? "null" : "ok"));
                    if (resource == null)
                    {
                        throw new InvalidOperationException("安装资源缺失");
                    }
                    using (var file = File.Create(zip))
                    {
                        resource.CopyTo(file);
                    }
                }

                Log("extract start");
                string rootFull = Path.GetFullPath(runtime).TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar;
                int count = 0;
                using (ZipArchive archive = ZipFile.OpenRead(zip))
                {
                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        string target = Path.GetFullPath(Path.Combine(runtime, entry.FullName));
                        if (!target.StartsWith(rootFull, StringComparison.OrdinalIgnoreCase))
                        {
                            throw new InvalidDataException("非法压缩包路径: " + entry.FullName);
                        }
                        if (entry.FullName.EndsWith("/", StringComparison.Ordinal) ||
                            entry.FullName.EndsWith("\\", StringComparison.Ordinal))
                        {
                            Directory.CreateDirectory(target);
                            continue;
                        }
                        string parent = Path.GetDirectoryName(target);
                        if (!string.IsNullOrEmpty(parent))
                        {
                            Directory.CreateDirectory(parent);
                        }
                        using (Stream input = entry.Open())
                        using (Stream output = File.Create(target))
                        {
                            input.CopyTo(output);
                        }
                        DeleteFile(target + ":Zone.Identifier");
                        count++;
                        if (count <= 60)
                        {
                            Log("file " + count + " " + entry.FullName);
                        }
                        if (count % 25 == 0 && progress != null)
                        {
                            progress(count);
                        }
                    }
                }
                Log("extract done " + count);
                if (progress != null)
                {
                    progress(count);
                }
                File.WriteAllText(marker, Version);
            }
            finally
            {
                try { File.Delete(zip); } catch { }
            }
        }
    }
}
