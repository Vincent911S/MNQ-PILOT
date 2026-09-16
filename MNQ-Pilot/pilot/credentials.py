"""Local masked credential entry. Never logs, stores, or echoes API key contents."""
import getpass
import sys

class CredentialInputError(ValueError): pass

def validate_credentials(username, key):
    username=username.strip();key=key.strip()
    if not username:raise CredentialInputError('Enter your TopstepX trading-platform username.')
    if not key:raise CredentialInputError('No API key was received. Paste the key into the masked field.')
    if any(ord(c)<32 or ord(c)==127 for c in username+key):
        raise CredentialInputError('A control character was received instead of clean text. Use the masked login window to paste the key.')
    if any(c.isspace() or not c.isascii() for c in key):
        raise CredentialInputError('The key contains whitespace or an invisible/non-ASCII character. Copy the complete API key value again.')
    if key[0] in ('"',"'") or key[-1] in ('"',"'"):
        raise CredentialInputError('Paste only the API key value, without quotation marks.')
    return username,key

def console_credentials():
    username=input('TopstepX trading-platform username: ')
    key=getpass.getpass('TopstepX API key (hidden; use terminal Paste/right-click): ')
    result=validate_credentials(username,key)
    print(f'Input received: {len(result[1])} API-key characters. Key contents remain hidden.')
    return result

def collect_credentials():
    """Tk Entry handles normal Ctrl+V paste, independently of console getwch behavior."""
    if sys.platform == 'darwin':
        print('Mac login uses Terminal. Paste the hidden API key with Command+V, then press Return.')
        return console_credentials()
    try:
        import tkinter as tk
        from tkinter import ttk,messagebox
        root=tk.Tk()
    except Exception:
        # No credential has been read yet; the diagnostic never includes exception text.
        print('Desktop login window unavailable; using a validated hidden terminal prompt.')
        return console_credentials()
    result=[]
    root.title('MNQ Pilot — TopstepX login');root.geometry('540x400');root.minsize(520,370)
    frame=ttk.Frame(root,padding=22);frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Connect TopstepX',font=('Segoe UI',16,'bold')).pack(anchor='w')
    ttk.Label(frame,text='Use your trading-platform username and the key from TopstepX Settings → API.',wraplength=470).pack(anchor='w',pady=(6,15))
    ttk.Label(frame,text='TopstepX username').pack(anchor='w')
    username=tk.StringVar();key=tk.StringVar()
    user_entry=ttk.Entry(frame,textvariable=username,font=('Segoe UI',11));user_entry.pack(fill='x',pady=(4,10))
    shortcut='Command+V' if sys.platform=='darwin' else 'Ctrl+V'
    ttk.Label(frame,text=f'API key — paste using {shortcut}').pack(anchor='w')
    key_entry=ttk.Entry(frame,textvariable=key,show='•',font=('Segoe UI',11));key_entry.pack(fill='x',pady=(4,5))
    count=tk.StringVar(value='0 characters received')
    key.trace_add('write',lambda *args:count.set(f'{len(key.get())} characters received · key stays hidden'))
    ttk.Label(frame,textvariable=count).pack(anchor='w')
    ttk.Label(frame,text='Credentials stay on this computer and are not saved to disk.',wraplength=470).pack(anchor='w',pady=(10,10))
    def close():
        key.set('');username.set('');root.destroy()
    def submit(event=None):
        try:values=validate_credentials(username.get(),key.get())
        except CredentialInputError as error:
            messagebox.showerror('Check login input',str(error),parent=root);return
        result.append(values);close()
    row=ttk.Frame(frame);row.pack(fill='x')
    ttk.Button(row,text='Cancel',command=close).pack(side='right')
    ttk.Button(row,text='Continue',command=submit).pack(side='right',padx=8)
    root.protocol('WM_DELETE_WINDOW',close);root.bind('<Return>',submit);root.bind('<Escape>',lambda e:close())
    user_entry.focus_set();root.lift();root.mainloop()
    if not result:raise KeyboardInterrupt
    print(f'Input received: {len(result[0][1])} API-key characters. Key contents remain hidden.')
    return result[0]
