import sys, threading, traceback, time

def dump_stacks():
    time.sleep(3)
    print("\n--- STACK DUMP ---")
    for thread_id, frame in sys._current_frames().items():
        print(f"\nThread {thread_id}:")
        traceback.print_stack(frame)
    sys.exit(1)

threading.Thread(target=dump_stacks, daemon=True).start()

print("Importing lumen.main...")
import lumen.main
print("Imported successfully!")
