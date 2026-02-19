import os
import logging
from flask import url_for

logger = logging.getLogger(__name__)

def create_resource_url(file_path, output_folder, resource_type, url_for_func):
    """
    Create a URL for a resource file, with fallback mechanisms.
    
    Args:
        file_path: The full path to the file
        output_folder: The base output folder
        resource_type: Type of resource (images, maps, reports)
        url_for_func: The url_for function from Flask
        
    Returns:
        URL string or None if the file cannot be found
    """
    logger.info(f"Creating URL for {resource_type} file: {file_path}")
    
    if not file_path:
        logger.error(f"No file path provided for {resource_type}")
        return None
        
    # Check if the file exists
    if os.path.exists(file_path):
        try:
            # Get relative path and convert backslashes to forward slashes for URL
            rel_path = os.path.relpath(file_path, output_folder)
            rel_path = rel_path.replace('\\', '/')
            url = url_for_func('output_files', filename=rel_path)
            logger.info(f"URL created: {url}")
            return url
        except Exception as e:
            logger.error(f"Error creating URL: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
    else:
        logger.error(f"File not found: {file_path}")
        
    # Try fallback: look for the file by basename in the appropriate subdirectory
    try:
        base_filename = os.path.basename(file_path)
        subdir = os.path.join(output_folder, resource_type)
        
        if os.path.exists(subdir):
            for file in os.listdir(subdir):
                if file == base_filename:
                    found_path = os.path.join(resource_type, file)
                    url = url_for_func('output_files', filename=found_path)
                    logger.info(f"Found file by basename, URL: {url}")
                    return url
                    
            # If we get here, we didn't find the exact filename
            # Try to find any file with a similar prefix (for timestamp-based filenames)
            prefix = base_filename.split('_')[0]
            for file in os.listdir(subdir):
                if file.startswith(prefix):
                    found_path = os.path.join(resource_type, file)
                    url = url_for_func('output_files', filename=found_path)
                    logger.info(f"Found file with similar prefix, URL: {url}")
                    return url
    except Exception as e:
        logger.error(f"Error in fallback URL creation: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        
    # If all else fails, return None
    return None
