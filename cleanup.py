import os
import time

def auto_cleanup(days=15):
    """15 ദിവസത്തിൽ കൂടുതൽ പഴക്കമുള്ള കാഷെ, ഇമേജുകൾ എന്നിവ നീക്കം ചെയ്യുന്നു"""
    folders_to_clean = ["downloaded_images", "Ready_For_Designer"]
    now = time.time()
    cutoff = now - (days * 86400) # 15 ദിവസത്തെ സെക്കൻഡുകൾ
    deleted_count = 0

    for folder in folders_to_clean:
        if os.path.exists(folder):
            for filename in os.listdir(folder):
                file_path = os.path.join(folder, filename)
                if os.path.isfile(file_path):
                    if os.stat(file_path).st_mtime < cutoff:
                        try:
                            os.remove(file_path)
                            deleted_count += 1
                        except:
                            pass
    return deleted_count