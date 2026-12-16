import concurrent.futures
import threading
from PyQt6.QtCore import QObject, pyqtSignal


class AsyncProcessor(QObject):
    """Manages asynchronous image processing tasks."""

    processing_complete = pyqtSignal(str, bool, str)  # (input_path, success, message)

    def __init__(self, max_threads=2):
        super().__init__()
        self.max_threads = max_threads
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_threads)
        self.futures = {}  # Maps input_paths to futures
        self.lock = threading.Lock()

    def process_image(self, process_func, input_path, input_folder, parameters, output_folder, output_suffix):
        """
        Queue an image for processing in background.

        Args:
            process_func: Function to process the image
            input_path: Path to input image (relative to folder)
            input_folder: Input folder path
            parameters: Dictionary of parameters
            output_folder: Output folder path (optional)
            output_suffix: If passed, replaces Path(input_path).suffix
        """
        # Cancel any existing task for this input path
        self.cancel_task(input_path)

        # Create a new task
        with self.lock:
            future = self.executor.submit(
                self._process_task,
                process_func,
                input_path,
                input_folder,
                parameters,
                output_folder,
                output_suffix
            )
            self.futures[input_path] = future

            # Add callback to handle completion
            future.add_done_callback(
                lambda f, op=input_path: self._task_completed(f, op)
            )

    def _process_task(self, process_func, input_path, input_folder, parameters, output_folder, output_suffix):
        """Worker function that processes a single image."""
        try:
            return process_func(input_path, input_folder, parameters, output_folder, output_suffix)
        except Exception as e:
            return False, str(e)

    def _task_completed(self, future, input_path):
        """Called when a task is completed."""
        # Remove from futures dict without lock to avoid deadlock
        # This is safe because we're only removing our own entry
        if input_path in self.futures and self.futures[input_path] == future:
            del self.futures[input_path]

        try:
            result = future.result()
            if isinstance(result, tuple) and len(result) == 2:
                success, message = result
            else:
                print(f"WARNING: Expected tuple with 2 elements, got {type(result)} with {len(result)} elements")
                success = bool(result)
                message = ""
            self.processing_complete.emit(input_path, success, message)
        except concurrent.futures.CancelledError:
            pass
        except Exception as e:
            self.processing_complete.emit(input_path, False, str(e))

    def cancel_task(self, input_path):
        """Cancel a task for the given output path if it exists."""
        with self.lock:
            if input_path in self.futures:
                future = self.futures[input_path]
                future.cancel()
                del self.futures[input_path]

    def cancel_all_tasks(self):
        """Cancel all pending tasks."""
        with self.lock:
            for future in self.futures.values():
                future.cancel()
            self.futures.clear()

    def shutdown(self):
        """Shut down the executor."""
        self.cancel_all_tasks()
        self.executor.shutdown(wait=False)
